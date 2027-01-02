"""The speed test against Cloudflare (ui-settings.md 1, research r8): delay and jitter from empty requests, then
several downloads for a fixed time, then several uploads, with an empty request beside each to see the delay under load.
The first seconds of a phase are not counted, a request is always under 100 MB (above it the server answers 403), and no
direction uses more than 1.5 GB. What else used the line is measured too, so that a low figure can be explained. A phase
ends with its time, whatever is still on its way, so that a slow line gets its figure too."""
import asyncio
import re
import ssl
import statistics
import time
from dataclasses import dataclass
from email.utils import parsedate_to_datetime

import httpx

from ..context import VpcError
from .meter import Meter, most, quiet

BASE = "https://speed.cloudflare.com"
AGENT = "vpc-speedtest/1"               # Python's own name is answered with 403
MOST_PER_REQUEST = 99_999_999
PIECE = 1 << 16
LONGEST_WAIT = 5.0                      # seconds that a 429 is waited for inside a test
PROBE_WAIT = 5.0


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
    quiet: float = 1.5          # before anything is sent: what the line carries without us


PLAN = Plan()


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


def _limited(seconds: float) -> VpcError:
    """The server limits a public address for a while, an hour at times: said with how long, and never sat out."""
    wait = f" Try again in about {round(seconds / 60)} minutes." if seconds >= 90 else " Try again in a few minutes."
    return VpcError("failed", "The speed test server limits how much may be tested from this line." + wait)


async def _hold(answer: httpx.Response, refused: int, plan: "Plan") -> None:
    """A 429: waited for when the server asks for a moment, else the test ends here."""
    seconds = _wait(answer)
    if refused >= plan.tries or seconds > LONGEST_WAIT:
        raise _limited(seconds)
    await asyncio.sleep(seconds)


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
            raise _limited(_wait(answer))
        ray = answer.headers.get("cf-ray", "")
        return max(first - _server_ms(answer.headers), 0), ray.rpartition("-")[2] or None


async def _download(client, plan: Plan, meter: Meter) -> None:
    refused = 0
    while not meter.over:
        async with client.stream("GET", f"{BASE}/__down", params={"bytes": plan.down_bytes}) as answer:
            _refused(answer)
            if answer.status_code == 429:
                refused += 1
                await _hold(answer, refused, plan)
                continue
            async for piece in answer.aiter_raw():     # as it comes: on a slow line a full piece takes too long
                meter.add(len(piece))
                if meter.over:
                    return


async def _upload(client, plan: Plan, meter: Meter) -> None:
    zeros, refused, size = bytes(PIECE), 0, plan.up_bytes

    async def body():
        left = size
        while left:
            piece = zeros[:left] if left < PIECE else zeros
            left -= len(piece)
            meter.add(len(piece))           # handed over to the connection
            yield piece

    while not meter.over:
        try:
            answer = await client.post(f"{BASE}/__up", content=body(), headers={"Content-Length": str(size)})
        except httpx.TransportError:
            # refusing before it has read all of it, a server cuts the connection; asked with nothing, it says why
            answer = await client.post(f"{BASE}/__up", content=b"")
            if answer.status_code < 400:
                raise
        _refused(answer)
        if answer.status_code == 429:
            refused += 1
            await _hold(answer, refused, plan)


async def _probes(line, count: int) -> tuple[list[float], str | None]:
    """The delay at rest. A probe that gets lost is left out; three in a row end the test."""
    found, colo, lost = [], None, 0
    for _ in range(count):
        try:
            ms, colo = await asyncio.wait_for(delay(line), PROBE_WAIT)
            found.append(ms)
            lost = 0
        except (httpx.HTTPError, asyncio.TimeoutError):
            lost += 1
            if lost == 3 or (not found and lost == 2):
                raise
    if not found:
        raise VpcError("failed", "The speed test server does not answer.")
    return found, colo


async def _stream(work, client, plan: Plan, meter: Meter) -> None:
    """One of the streams. A connection that breaks is opened again; one that breaks every time ends the test."""
    for left in reversed(range(plan.tries)):
        try:
            return await work(client, plan, meter)
        except httpx.TransportError:
            if not left:
                raise


async def _phase(client, probe, plan: Plan, name: str, streams: int, work, meter: Meter, report) -> tuple:
    """(Mbit/s, delay under load, Mbit/s of others) of one direction."""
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
            report(name, meter.live(), meter.total)
            await asyncio.sleep(0.25)

    side = [asyncio.ensure_future(load()), asyncio.ensure_future(tell())]
    loads = [asyncio.ensure_future(_stream(work, client, plan, meter)) for _ in range(streams)]
    try:
        done, _ = await asyncio.wait(loads, timeout=meter.until - meter.start, return_when=asyncio.FIRST_EXCEPTION)
        for task in done:
            task.result()
    finally:
        for task in (*side, *loads):
            task.cancel()
        await asyncio.gather(*side, *loads, return_exceptions=True)
    if not meter.mbps():
        raise VpcError("failed", "The speed test server does not answer.")
    report(name, meter.mbps(), meter.total)
    return meter.mbps(), statistics.median(seen) if seen else None, meter.others()


def client() -> httpx.AsyncClient:
    """It trusts the certificates of the system, not a list of its own, so that a company's authority works."""
    return httpx.AsyncClient(headers={"User-Agent": AGENT}, timeout=15, trust_env=False,
                             verify=ssl.create_default_context(),
                             limits=httpx.Limits(max_connections=8, max_keepalive_connections=8))


async def run(report, loss, plan: Plan | None = None, clock=time.monotonic, used=lambda: None) -> dict:
    """report(phase, mbps, all bytes so far) as it goes on; loss() -> percent of pings that never came back, or None;
    used() -> the (received, sent) bytes of the port the test goes through, or None."""
    plan = plan or PLAN
    assert plan.down_bytes <= MOST_PER_REQUEST and plan.up_bytes <= MOST_PER_REQUEST
    pings = None
    try:
        async with client() as line, client() as probe:
            report("ping", 0, 0)
            pings = asyncio.ensure_future(loss())
            quiet_down, quiet_up = await quiet(used, plan.quiet, clock)
            # both connections stand before anything is measured (research r8, 8); two tries, for one may get lost
            await _probes(line, 2)
            await _probes(probe, 2)
            samples, colo = await _probes(line, plan.probes)
            lost = await pings              # what drowns later in the test's own data is no loss of the line
            down = Meter(plan.down_warm, plan.down_seconds, plan.cap, clock, used, 0)
            down_mbps, down_loaded, down_others = await _phase(line, probe, plan, "down", plan.down_streams, _download,
                                                               down, report)
            up = Meter(plan.up_warm, plan.up_seconds, plan.cap, clock, used, 1)
            up_mbps, up_loaded, up_others = await _phase(
                line, probe, plan, "up", plan.up_streams, _upload, up,
                lambda phase, mbps, size: report(phase, mbps, down.total + size))
    except (httpx.HTTPError, asyncio.TimeoutError) as error:
        raise VpcError("failed", "The speed test server does not answer.") from error
    finally:
        if pings and not pings.done():
            pings.cancel()
    steps = [abs(a - b) for a, b in zip(samples, samples[1:])]
    return {"colo": colo, "idle_ms": _round(statistics.median(samples)),
            "jitter_ms": _round(sum(steps) / len(steps) if steps else 0), "loss_pct": lost,
            "down_mbps": _round(down_mbps), "up_mbps": _round(up_mbps), "loaded_down_ms": _round(down_loaded),
            "loaded_up_ms": _round(up_loaded), "bytes_down": down.total, "bytes_up": up.total,
            "other_down_mbps": most(quiet_down, down_others), "other_up_mbps": most(quiet_up, up_others)}


def _round(value):
    return None if value is None else round(value, 1)
