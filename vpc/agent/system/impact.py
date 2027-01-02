"""`power.impact` (what stops with the PC: on a shared one what colleagues depend on) and `power.wake` (the magic packet
that switches another PC on)."""
import asyncio
import json
import os
import socket
from fnmatch import fnmatchcase

from ...common import pcs, protect
from ..context import VpcError
from . import containers, sessions, sysfs, unixhttp


def wakes(config: dict) -> dict[str, str]:
    """name -> the address of its network port, for the PCs that this one can switch on (contracts 2, `wake`)."""
    if config.get("pcs"):                   # an installed PC: the list says it, the key of agent.json is not read
        return {p.name: p.wake for p in pcs.peers() if p.wake}
    return config.get("wake") or {}


async def _services(ctx) -> list[dict]:
    wanted = protect.GIRNI_DEPENDS["service"]
    _, out, _ = await ctx.run(["systemctl", "is-active", "--", *(f"{n}.service" for n in wanted)], timeout=10)
    states = out.split()
    if len(states) != len(wanted):          # an empty list would tell him that nothing stops
        raise VpcError("failed", f"{ctx.pc} did not say which services run.")
    return [{"name": name, "why": wanted[name]} for name, state in zip(wanted, states) if state == "active"]


def _containers() -> list[dict]:
    wanted = protect.GIRNI_DEPENDS["container"]
    if not containers.running():
        return []
    try:
        listed = unixhttp.get_json(containers.SOCKET, "/containers/json")
    except (OSError, ValueError):
        return [{"name": "Docker's containers", "why": "Docker did not say which ones run."}]
    found = []
    for one in listed:
        name = (one.get("Names") or [""])[0].lstrip("/")
        project = (one.get("Labels") or {}).get("com.docker.compose.project", "")
        if why := wanted.get(name) or wanted.get(project):
            found.append({"name": name, "why": why})
    return found


def _programs() -> list[dict]:
    wanted, found = protect.GIRNI_DEPENDS["process"], {}
    for pid in sysfs.listing(sysfs.PROC):
        if not pid.isdigit():
            continue
        first = sysfs.text(sysfs.proc(pid, "cmdline"), "").split("\0")[0]
        name = os.path.basename(first)
        for pattern, why in wanted.items():
            if fnmatchcase(name, pattern) or fnmatchcase(first, pattern):
                found[name] = why
    return [{"name": name, "why": why} for name, why in sorted(found.items())]


async def impact(ctx, args: dict) -> dict:
    running = []
    if protect.is_shared(ctx.pc):
        services = await _services(ctx)
        boxes, programs = await asyncio.gather(asyncio.to_thread(_containers), asyncio.to_thread(_programs))
        running = services + boxes + programs
    users: dict[str, int | None] = {}
    for row in await sessions.rows(ctx):
        known = [i for i in (users.get(row["user"]), row["idle_s"]) if i is not None]
        users[row["user"]] = min(known) if known else None
    return {"running": running, "users": [{"user": user, "idle_s": idle} for user, idle in users.items()]}


def send(packet: bytes, address: str) -> None:
    with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as sock:
        sock.setsockopt(socket.SOL_SOCKET, socket.SO_BROADCAST, 1)
        sock.sendto(packet, (address, 9))


async def wake(ctx, args: dict) -> None:
    address = wakes(ctx.config).get(args["name"])
    if not address:
        raise VpcError("not_found", f"{ctx.pc} does not know how to switch {args['name'][:20]} on.")
    try:
        mac = bytes.fromhex(str(address).replace(":", "").replace("-", ""))
    except ValueError:
        mac = b""
    if len(mac) != 6:
        raise VpcError("failed", f"The network address of {args['name']} in the settings of {ctx.pc} is wrong.")
    rc, out, _ = await ctx.run(["ip", "-j", "-4", "address", "show"], timeout=10)
    targets = [a["broadcast"] for port in (json.loads(out) if rc == 0 else [])
               if sysfs.listing(sysfs.under_sys("class/net", port["ifname"], "device"))      # not Docker's
               for a in port.get("addr_info", []) if "broadcast" in a]
    if not targets:
        raise VpcError("failed", f"No network port of {ctx.pc} can send the signal.")
    packet, sent = b"\xff" * 6 + mac * 16, 0
    for target in targets:
        try:
            await asyncio.to_thread(send, packet, target)
            sent += 1
        except OSError:                         # a port without a cable must not keep the signal from the others
            continue
    if not sent:
        raise VpcError("failed", f"No network port of {ctx.pc} can send the signal.")
