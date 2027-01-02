"""The topic `netuse`: what each program sends and receives now (ui-settings.md 1). Programs from the counters of their
TCP sockets (asked from the kernel, sockdiag.py), every container with a network of its own from the counters of that
network. A socket whose other end is this PC or a Docker network is left out, because its bytes never cross the line.
`other` is what the hardware ports carried beyond all that: UDP, short connections and what the kernel does."""
import asyncio
import ipaddress
import json
import os
import re
import time
from pathlib import Path

from .. import env as programs
from ..context import VpcError
from ..system import unixhttp
from . import commands, counters, owners, sockdiag

CGROUP = "/sys/fs/cgroup/system.slice"
PROC = "/proc"
DOCKER_SOCKET = "/var/run/docker.sock"
DOCKER_PID = "/var/run/docker.pid"       # only there while Docker runs: a connect alone would start a stopped one
SHOWN = 30
OLD, APART, LIST_WAIT = 5.0, 1.0, 10.0   # LIST_WAIT: containers and own addresses change seldom


def _unescape(text: str) -> str:
    """systemd writes each byte of another letter by itself: `\\xc3\\xa9` is one é."""
    return re.sub(r"(?:\\x[0-9a-f]{2})+",
                  lambda hit: bytes.fromhex(hit[0].replace("\\x", "")).decode("utf-8", "replace"), text)


def label(name: str, cgroup: str, containers: dict[str, str]) -> tuple[str, str]:
    """Who a socket belongs to -> (name, kind). A container and a desktop app are named by their control group, whatever
    the program inside calls itself; else the program, where it can be told."""
    unit = cgroup.rsplit("/", 1)[-1]
    if found := re.fullmatch(r"docker-([0-9a-f]{12,64})\.scope", unit):
        return containers.get(found[1], found[1][:12]), "container"
    if found := re.fullmatch(r"app-(?:gnome-|flatpak-)?(.+?)-\d+\.scope", unit):
        return _unescape(found[1]), "app"
    if found := re.match(r"snap\.([a-z0-9-]+)\.", unit):
        return found[1], "app"
    if name:
        return name, "process"
    if unit.endswith(".service"):
        return _unescape(unit.removesuffix(".service")), "service"
    return _unescape(unit) or "unknown", "process"


def needs_program(cgroup: str) -> bool:
    return label("", cgroup, {})[1] in ("service", "process")


def local_networks(text: str) -> tuple[set, list]:
    """(this PC's own addresses, the Docker networks on it), from `ip -j addr`."""
    own, nets = set(), []
    for device in json.loads(text or "[]"):
        docker = device.get("ifname") == "docker0" or device.get("ifname", "").startswith("br-")
        for one in device.get("addr_info", []):
            try:
                address = ipaddress.ip_address(one["local"])
                own.add(address)
                if docker:
                    nets.append(ipaddress.ip_network(f"{address}/{one['prefixlen']}", strict=False))
            except (ValueError, KeyError):
                continue
    return own, nets


def crosses_the_line(peer, own: set, nets: list) -> bool:
    return peer is not None and not peer.is_loopback and not peer.is_unspecified and peer not in own \
        and not any(peer in net for net in nets)


def _docker() -> list[tuple[str, str, str]]:
    """(id, name, network mode) of every running container. Nothing else is read from Docker's answer."""
    if not os.path.exists(DOCKER_PID):
        return []
    try:
        found = unixhttp.get_json(DOCKER_SOCKET, "/containers/json", timeout=5)
        return [(c["Id"], (c.get("Names") or ["/?"])[0].lstrip("/"), c.get("HostConfig", {}).get("NetworkMode", ""))
                for c in found]
    except (OSError, ValueError, KeyError, TypeError):
        return []


def namespace(ident: str) -> tuple[int, int] | None:
    """(received, sent) of the network of a container, without its loopback; None when it cannot be read."""
    try:
        pid = Path(CGROUP, f"docker-{ident}.scope", "cgroup.procs").read_text().split()[0]
        lines = Path(PROC, str(int(pid)), "net", "dev").read_text().splitlines()[2:]
    except (OSError, IndexError, ValueError):
        return None
    rx = tx = 0
    for line in lines:
        iface, _, figures = line.partition(":")
        words = figures.split()
        if iface.strip() != "lo" and len(words) >= 9:
            rx, tx = rx + int(words[0]), tx + int(words[8])
    return rx, tx


class Use:
    def __init__(self, clock=time.monotonic, sleep=asyncio.sleep):
        self.clock, self.sleep = clock, sleep
        self.last = None                                    # (when, sample)
        self.listed = (None, [], (set(), []))               # (when, containers, own addresses and Docker networks)
        self.groups, self.owners = owners.Groups(clock), owners.Owners()
        self.lock = asyncio.Lock()

    def _sample(self, containers: list, own: set, nets: list) -> dict:
        """One look at sockets, containers and ports. It blocks: run it in a thread."""
        every = sockdiag.dump()
        crossing = [s for s in every if crosses_the_line(s["peer"], own, nets)]
        wanted: dict[str, set[int]] = {}
        for one in crossing:
            one["cgroup"] = self.groups.path(one["group"])
            # a group that is not known yet (a new terminal) waits: each socket is looked for only once
            if one["inode"] and one["cgroup"] and needs_program(one["cgroup"]):
                wanted.setdefault(one["cgroup"], set()).add(one["inode"])
        self.owners.find(wanted, {s["inode"] for s in every})
        names = {ident: name for ident, name, _ in containers}
        found = {s["sk"]: (label(self.owners.names.get(s["inode"], ""), s["cgroup"], names), s["sent"], s["received"])
                 for s in crossing}
        apart = {name: namespace(ident) for ident, name, mode in containers
                 if mode != "host" and not mode.startswith("container:")}     # its figures are the other one's
        total = counters.counters()
        return {"sockets": found, "containers": {name: now for name, now in apart.items() if now},
                "ports": (sum(rx for rx, _ in total.values()), sum(tx for _, tx in total.values()))}

    async def take(self, ctx) -> dict:
        now = self.clock()
        if self.listed[0] is None or now - self.listed[0] >= LIST_WAIT:
            containers = await programs.in_thread(_docker)
            addresses = local_networks(await commands.out(ctx, ["ip", "-j", "addr"]))
            self.listed = (now, containers, addresses)
        _, containers, (own, nets) = self.listed
        try:
            return await programs.in_thread(self._sample, containers, own, nets)
        except OSError as error:
            raise VpcError("failed", "The kernel does not list the connections.") from error

    @staticmethod
    def figure(before: dict, now: dict, seconds: float) -> dict:
        rows: dict[tuple, list] = {}                        # (name, kind) -> [up, down, sockets]
        for sk, (who, sent, received) in now["sockets"].items():
            _, old_sent, old_received = before["sockets"].get(sk, (who, 0, 0))     # a new socket counts in full
            row = rows.setdefault(who, [0, 0, 0])
            row[0] += max(sent - old_sent, 0)
            row[1] += max(received - old_received, 0)
            row[2] += 1
        for name, (rx, tx) in now["containers"].items():
            if name in before["containers"]:
                old_rx, old_tx = before["containers"][name]
                row = rows.setdefault((name, "container"), [0, 0, 0])
                row[0] += max(tx - old_tx, 0)
                row[1] += max(rx - old_rx, 0)
        up, down = sum(r[0] for r in rows.values()), sum(r[1] for r in rows.values())
        (rx, tx), (old_rx, old_tx) = now["ports"], before["ports"]
        apps = [{"name": name, "kind": kind, "up_bps": r[0] / seconds, "down_bps": r[1] / seconds, "sockets": r[2]}
                for (name, kind), r in rows.items() if r[0] + r[1] or kind == "container"]
        apps.sort(key=lambda a: (-(a["up_bps"] + a["down_bps"]), a["name"]))
        return {"apps": apps[:SHOWN], "other": {"up_bps": max(tx - old_tx - up, 0) / seconds,
                                               "down_bps": max(rx - old_rx - down, 0) / seconds}}

    async def read(self, ctx, args: dict) -> dict:
        async with self.lock:
            if self.last is None or self.clock() - self.last[0] > OLD:
                first = await self.take(ctx)
                self.last = (self.clock(), first)           # after it, for Docker may take seconds to answer
                await self.sleep(APART)
            sample, at = await self.take(ctx), self.clock()
            answer = self.figure(self.last[1], sample, max(at - self.last[0], 0.001))
            self.last = (at, sample)
            return answer


USE = Use()
