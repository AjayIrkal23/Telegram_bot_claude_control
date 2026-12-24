"""The topic `updates`: apt (with the security ones marked), snaps, firmware. apt's dry run takes seconds of processor
time, so its answer holds until apt's lists or dpkg's state change; snapd and fwupd are asked every 10 minutes."""
import asyncio
import json
import os
import time

from ..context import VpcError
from . import identity, packages, unixhttp

STAMP = "/var/lib/apt/periodic/update-success-stamp"
LISTS = "/var/lib/apt/lists"
STATUS = "/var/lib/dpkg/status"
SNAPD = "/run/snapd.socket"
_FOR = 600
_apt: tuple | None = None                   # (what it was read from, rows)
_others: tuple[float, list, list] | None = None


def forget() -> None:
    """For tests."""
    global _apt, _others
    _apt = _others = None


def _mtime(path: str) -> float:
    try:
        return os.stat(path).st_mtime
    except OSError:
        return 0.0


async def _packages(ctx) -> list[dict]:
    global _apt
    seen = (_mtime(LISTS), _mtime(STATUS))
    if _apt and _apt[0] == seen:
        return _apt[1]
    rc, out, _ = await ctx.run(packages.simulate_argv("upgrade", []), env=packages.ENV, timeout=100)
    if rc != 0:
        raise VpcError("failed", "apt could not say what would be upgraded.")
    rows = [{"name": name, "from": old or None, "to": new, "security": "-security" in source}
            for name, old, new, source in packages.parse(out)[0]]
    _apt = (seen, rows)
    return rows


async def _snaps(ctx) -> list[dict]:
    try:
        found = await asyncio.to_thread(unixhttp.get_json, SNAPD, "/v2/find?select=refresh", 15)
    except (OSError, ValueError):
        return []
    return [{"name": s["name"], "version": s.get("version", "")} for s in found.get("result") or []]


async def _firmware(ctx) -> list[dict]:
    try:
        _, out, _ = await ctx.run(["fwupdmgr", "get-updates", "--json"], timeout=15)
        devices = json.loads(out).get("Devices") or []
    except (VpcError, ValueError, AttributeError):
        return []
    return [{"device": d["DeviceId"], "name": d.get("Name", ""), "from": d.get("Version", ""),
             "to": d["Releases"][0].get("Version", "")} for d in devices if d.get("Releases")]


async def _rest(ctx) -> tuple[list, list]:
    global _others
    if not _others or time.monotonic() - _others[0] >= _FOR:
        snap, firmware = await asyncio.gather(_snaps(ctx), _firmware(ctx))
        _others = (time.monotonic(), snap, firmware)
    return _others[1], _others[2]


async def _automatic(ctx) -> bool:
    rc, out, _ = await ctx.run(["apt-config", "dump", "APT::Periodic::Unattended-Upgrade"], timeout=15)
    return rc == 0 and '"1"' in out


async def read(ctx, args) -> dict:
    apt, (snap, firmware), auto = await asyncio.gather(_packages(ctx), _rest(ctx), _automatic(ctx))
    listed = _mtime(STAMP) or _mtime(LISTS)
    return {"apt": apt, "snap": snap, "firmware": firmware, "reboot_required": identity.reboot_required(),
            "auto": auto, "listed_at": int(listed)}
