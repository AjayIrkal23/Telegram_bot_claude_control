"""The speed test against Cloudflare (ui-settings.md 1, research r8): delay and jitter from empty requests, then
several downloads for a fixed time, then several uploads, with an empty request beside each to see the delay under load.
The first seconds of a phase are not counted, a request is always under 100 MB (above it the server answers 403), and no
direction uses more than 1.5 GB."""
import asyncio
import re
import statistics
import time
from dataclasses import dataclass
from email.utils import parsedate_to_datetime

import httpx

from ..context import VpcError

BASE = "https://speed.cloudflare.com"
AGENT = "vpc-speedtest/1"               # Python's own name is answered with 403
MOST_PER_REQUEST = 99_999_999
PIECE = 1 << 16


@dataclass(frozen=True)
class Plan:
    down_streams: int = 6
    down_bytes: int = 25_000_000
    down_seconds: float = 10.0
    down_warm: float = 2.0
    up_streams: int = 4
    up_bytes: int = 5_000_000
    up_seconds: float = 11.0
    up_warm: float = 3.0
    probes: int = 20
    probe_every: float = 0.4
    cap: int = 1_500_000_000
    tries: int = 3


PLAN = Plan()


class _Meter:
    """What has crossed the line in one direction: all of it, and what came after the warm-up."""

    def __init__(self, warm: float, seconds: float, cap: int, clock):
        self.clock, self.cap = clock, cap
        self.start = clock()
        self.from_, self.until = self.start + warm, self.start + seconds
        self.total = self.counted = 0

    def add(self, size: int) -> None:
        self.total += size
        if self.clock() >= self.from_:
            self.counted += size

    @property
    def over(self) -> bool:
        return self.clock() >= self.until or self.total >= self.cap

    def mbps(self) -> float:
        seconds = min(self.clock(), self.until) - self.from_
        return self.counted * 8 / seconds / 1e6 if seconds > 0 else 0.0


def _refused(answer: httpx.Response) -> None:
    if answer.status_code == 403:
        raise VpcError("failed", "The speed test server refused the request (403).")
    if answer.status_code >= 400 and answer.status_code != 429:
        raise VpcError("failed", f"The speed test server answered {answer.status_code}.")


def _wait(answer: httpx.Response) -> float:
    """What a 429 asks for: seconds, or a date; five seconds when it says neither."""
    text = answer.headers.get("retry-after", "")
    try:
        return max(float(text), 0)
    except ValueError:
        try:
            return max(parsedate_to_datetime(text).timestamp() - time.time(), 0)
        except (TypeError, ValueError):
            return 5.0


def _server_ms(headers) -> float:
    """The time the server itself took, from its Server-Timing; it is no delay of the line. Cloudflare names more than
    one part (`cfSpeedEdge`, `cfSpeedWorker`), so all of its durations count."""
    return sum(float(found[1]) for entry in headers.get("server-timing", "").split(",")
               if entry.strip().startswith("cf") and (found := re.search(r"dur=([\d.]+)", entry)))


async def delay(client: httpx.AsyncClient, clock=time.monotonic) -> tuple[float, str | None]:
    """(milliseconds to the first byte of an empty answer without the server's own time, the server's city)."""
    began = clock()
    async with client.stream("GET", f"{BASE}/__down", params={"bytes": 0}) as answer:
        first = (clock() - began) * 1000
        await answer.aread()            # an answer left unread closes the connection, and the next pays its set-up
        _refused(answer)
        if answer.status_code == 429:
            raise VpcError("failed", "The speed test server says: too many tests. Try again later.")
        ray = answer.headers.get("cf-ray", "")
        return max(first - _server_ms(answer.headers), 0), ray.rpartition("-")[2] or None


async def _download(client, plan: Plan, meter: _Meter) -> None:
    refused = 0
    while not meter.over:
        async with client.stream("GET", f"{BASE}/__down", params={"bytes": plan.down_bytes}) as answer:
            _refused(answer)
            if answer.status_code == 429:
                refused += 1
                if refused >= plan.tries:
                    raise VpcError("failed", "The speed test server says: too many tests. Try again later.")
                await asyncio.sleep(_wait(answer))
                continue
            async for piece in answer.aiter_raw(PIECE):
                meter.add(len(piece))
                if meter.over:
                    return


async def _upload(client, plan: Plan, meter: _Meter) -> None:
    zeros, refused, size = bytes(PIECE), 0, plan.up_bytes

    async def body():
        left = size
        while left:
            piece = zeros[:left] if left < PIECE else zeros
            left -= len(piece)
            meter.add(len(piece))           # handed over to the connection
            yield piece

    while not meter.over:
        answer = await client.post(f"{BASE}/__up", content=body(), headers={"Content-Length": str(size)})
        _refused(answer)
        if answer.status_code == 429:
            refused += 1
            if refused >= plan.tries:
                raise VpcError("failed", "The speed test server says: too many tests. Try again later.")
            await asyncio.sleep(_wait(answer))


async def _phase(client, probe, plan: Plan, name: str, streams: int, work, meter: _Meter, report) -> tuple:
    """(Mbit/s, delay under load) of one direction."""
    seen: list[float] = []

    async def load():
        while not meter.over:
            await asyncio.sleep(plan.probe_every)
            try:
                seen.append((await delay(probe))[0])
            except (httpx.HTTPError, VpcError):
                pass                            # a probe that is lost says nothing

    async def tell():
        while True:
            report(name, meter.mbps(), meter.total)
            await asyncio.sleep(0.25)

    side = [asyncio.ensure_future(load()), asyncio.ensure_future(tell())]
    loads = [asyncio.ensure_future(work(client, plan, meter)) for _ in range(streams)]
    try:
        await asyncio.wait_for(asyncio.gather(*loads), meter.until - meter.start + 30)
    finally:
        for task in (*side, *loads):
            task.cancel()
        await asyncio.wait({*side, *loads})
    report(name, meter.mbps(), meter.total)
    return meter.mbps(), statistics.median(seen) if seen else None


def client() -> httpx.AsyncClient:
    return httpx.AsyncClient(headers={"User-Agent": AGENT}, timeout=15, trust_env=False,
                             limits=httpx.Limits(max_connections=8, max_keepalive_connections=8))


async def run(report, loss, plan: Plan | None = None, clock=time.monotonic) -> dict:
    """report(phase, mbps, bytes) as it goes on; loss() -> percent of pings that never came back, or None."""
    plan = plan or PLAN
    assert plan.down_bytes <= MOST_PER_REQUEST and plan.up_bytes <= MOST_PER_REQUEST
    pings = None
    try:
        async with client() as line, client() as probe:
            report("ping", 0, 0)
            pings = asyncio.ensure_future(loss())
            await delay(line)
            await delay(probe)          # both connections stand before anything is measured (research r8, 8)
            samples, colo = [], None
            for _ in range(plan.probes):
                ms, colo = await delay(line)
                samples.append(ms)
            down = _Meter(plan.down_warm, plan.down_seconds, plan.cap, clock)
            down_mbps, down_loaded = await _phase(line, probe, plan, "down", plan.down_streams, _download, down, report)
            up = _Meter(plan.up_warm, plan.up_seconds, plan.cap, clock)
            up_mbps, up_loaded = await _phase(line, probe, plan, "up", plan.up_streams, _upload, up, report)
            lost = await pings
    except (httpx.HTTPError, asyncio.TimeoutError) as error:
        raise VpcError("failed", "The speed test server does not answer.") from error
    finally:
        if pings and not pings.done():
            pings.cancel()
    steps = [abs(a - b) for a, b in zip(samples, samples[1:])]
    return {"colo": colo, "idle_ms": _round(statistics.median(samples)),
            "jitter_ms": _round(sum(steps) / len(steps) if steps else 0), "loss_pct": lost,
            "down_mbps": _round(down_mbps), "up_mbps": _round(up_mbps), "loaded_down_ms": _round(down_loaded),
            "loaded_up_ms": _round(up_loaded), "bytes_down": down.total, "bytes_up": up.total}


def _round(value):
    return None if value is None else round(value, 1)
