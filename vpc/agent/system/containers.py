"""The topics `containers` and `container_logs`, from Docker's socket. Only id, name, image, state, status, ports and
the compose project are taken out of its answers: never `inspect`, which holds passwords. CPU and memory come from the
container's cgroup, because Docker's own figures take two seconds."""
import asyncio
import os
import re
from datetime import datetime, timezone

import aiohttp

from ...common import protect
from ..context import VpcError
from . import batch, journal, sysfs, unixhttp
from .sampler import Sampler

SOCKET = "/var/run/docker.sock"
DOCKER_PID = "/var/run/docker.pid"          # asked first: a look at the socket would start a stopped Docker
_LONGEST = 2000
_ID = re.compile(r"[0-9a-f]{12,64}")
_STAMP = re.compile(r"(\d{4}-\d\d-\d\dT\d\d:\d\d:\d\d)(\.\d+)?Z ?")
_PROJECT = "com.docker.compose.project"


def _scopes() -> str:
    return sysfs.under_sys("fs/cgroup/system.slice")


def _usage() -> dict[str, int]:
    """id -> microseconds of processor time since the container started."""
    found = {}
    for entry in sysfs.listing(_scopes()):
        if entry.startswith("docker-") and entry.endswith(".scope"):
            stat = sysfs.text(f"{_scopes()}/{entry}/cpu.stat", "")
            if m := re.search(r"^usage_usec (\d+)", stat, re.M):
                found[entry[7:-6]] = int(m[1])
    return found


def _share(before: dict, now: dict, seconds: float) -> dict:
    """Percent of one core, as `docker stats` counts it."""
    return {i: round(max(now[i] - before[i], 0) / seconds / 1e4, 1) for i in now if i in before}


def sampler(clock=None, sleep=None) -> Sampler:
    return Sampler(_usage, _share, **({"clock": clock, "sleep": sleep} if clock else {}))


SAMPLER = sampler()


def _memory(ident: str) -> int | None:
    """What the container holds, without the files that the kernel can drop at once: as `docker stats` counts it."""
    base = f"{_scopes()}/docker-{ident}.scope"
    used = sysfs.number(f"{base}/memory.current")
    idle = re.search(r"^inactive_file (\d+)", sysfs.text(f"{base}/memory.stat", ""), re.M)
    return None if used is None else max(used - (int(idle[1]) if idle else 0), 0)


def running() -> bool:
    return os.path.exists(DOCKER_PID)


def _listed(pc: str) -> list[dict]:
    if not running():                       # stopped since the page was opened
        raise VpcError("not_supported", f"Docker does not run on {pc}.")
    try:
        return unixhttp.get_json(SOCKET, "/containers/json?all=1")
    except PermissionError as error:
        raise VpcError("not_supported",
                       f"The app may not talk to Docker on {pc}: its user is not in the group docker.") from error
    except (OSError, ValueError) as error:
        raise VpcError("failed", "Docker does not answer.") from error


def _ports(ports: list[dict]) -> list[str]:
    """`0.0.0.0:8080->80/tcp`; the same port published on IPv6 is not said twice."""
    out, published = [], set()
    for p in sorted(ports, key=lambda p: ("PublicPort" not in p, ":" in p.get("IP", ""), p.get("PublicPort", 0),
                                          p["PrivatePort"])):
        inside = f"{p['PrivatePort']}/{p.get('Type', 'tcp')}"
        if "PublicPort" not in p:
            text = inside
        else:
            key = (p["PublicPort"], inside)
            if ":" in p.get("IP", "") and key in published:
                continue
            published.add(key)
            host = f"[{p['IP']}]" if ":" in p.get("IP", "") else p.get("IP", "0.0.0.0")
            text = f"{host}:{p['PublicPort']}->{inside}"
        if text not in out:
            out.append(text)
    return out


def _rows(pc: str) -> list[dict]:
    listed, cpu = _listed(pc), SAMPLER.read()
    rows = []
    for one in listed:
        ident = one["Id"]
        name = (one.get("Names") or [""])[0].lstrip("/")
        project = (one.get("Labels") or {}).get(_PROJECT, "")
        row = {"id": ident, "name": name, "image": one.get("Image", ""), "state": one.get("State", ""),
               "status": one.get("Status", ""), "project": project, "cpu": cpu.get(ident),
               "mem": _memory(ident),
               "ports": _ports(one.get("Ports") or [])}
        if verdict := protect.check("container", name, "stop", pc, also=[project]):
            row["protect"] = list(verdict)
        rows.append(row)
    return sorted(rows, key=lambda r: (r["project"] == "", r["project"], r["name"]))


async def read(ctx, args) -> dict:
    return {"rows": await asyncio.to_thread(_rows, ctx.pc)}


class Frames:
    """Docker's log stream: 8 bytes before each piece (kind, length) unless the container has a terminal of its own."""

    def __init__(self, push):
        self.push, self.data, self.framed = push, b"", None
        self.rest = {"out": b"", "err": b""}

    def feed(self, chunk: bytes) -> None:
        self.data += chunk
        if self.framed is None:
            if len(self.data) < 8:
                return
            self.framed = self.data[0] in (0, 1, 2) and self.data[1:4] == b"\0\0\0"
        if not self.framed:
            self._lines("out", self.data)
            self.data = b""
            return
        while len(self.data) >= 8:
            size = int.from_bytes(self.data[4:8], "big")
            if len(self.data) < 8 + size:
                return
            stream = "err" if self.data[0] == 2 else "out"
            self._lines(stream, self.data[8:8 + size])
            self.data = self.data[8 + size:]

    def _lines(self, stream: str, data: bytes) -> None:
        *lines, self.rest[stream] = (self.rest[stream] + data).split(b"\n")
        for line in lines:
            self.push((stream, line))
        if len(self.rest[stream]) > 4 * _LONGEST:               # a line that never ends is cut
            self.push((stream, self.rest[stream]))
            self.rest[stream] = b""

    def end(self) -> None:
        if self.data and not self.framed:
            self._lines("out", self.data)
        for stream, rest in self.rest.items():
            if rest:
                self.push((stream, rest))


def _row(item: tuple[str, bytes]) -> dict:
    stream, raw = item
    line = raw.decode("utf-8", "replace").rstrip("\r")
    stamp, when = _STAMP.match(line), None
    if stamp:
        moment = datetime.strptime(stamp[1], "%Y-%m-%dT%H:%M:%S").replace(tzinfo=timezone.utc)
        when = moment.timestamp() + float(f"0{(stamp[2] or '')[:7]}" or 0)
        line = line[stamp.end():]
    return {"t": when, "stream": stream, "line": journal.clean(line)[:_LONGEST]}


async def logs(ctx, args: dict, emit) -> None:
    ident, follow = args.get("id"), args.get("follow", False)
    if not isinstance(ident, str) or not _ID.fullmatch(ident) or not isinstance(follow, bool):
        raise VpcError("bad_args", "The id of a container, and follow true or false.")
    found = [c["Id"] for c in await asyncio.to_thread(_listed, ctx.pc) if c["Id"].startswith(ident)]
    if len(found) != 1:
        raise VpcError("not_found", "That container is not there any more.")
    params = {"stdout": "1", "stderr": "1", "timestamps": "1", "tail": "200", "follow": "1" if follow else "0"}

    async def produce(push) -> None:
        frames = Frames(push)
        timeout = aiohttp.ClientTimeout(total=None, sock_connect=5)
        try:
            async with aiohttp.ClientSession(connector=aiohttp.UnixConnector(SOCKET), timeout=timeout) as session:
                async with session.get(f"http://docker/containers/{found[0]}/logs", params=params) as answer:
                    if answer.status != 200:
                        raise VpcError("failed", "Docker does not give the output of this container.")
                    async for chunk in answer.content.iter_any():
                        frames.feed(chunk)
        except (aiohttp.ClientError, OSError) as error:
            raise VpcError("failed", "Docker does not answer.") from error
        frames.end()

    async def send(rows: list, skipped: int) -> None:
        await emit({"rows": rows, "skipped": skipped})
    await batch.pump(produce, _row, send)
