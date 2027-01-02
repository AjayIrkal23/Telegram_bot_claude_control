"""The topic `updates`: apt (with the security ones marked), snaps, firmware. apt's dry run takes seconds of processor
time, so its answer holds until apt's lists or dpkg's state change; snapd and fwupd are asked every 10 minutes, and at
once when a snap was put there or a firmware was updated."""
import asyncio
import json
import os
import re
import time

from ...common import mask
from ..context import VpcError
from . import identity, packages, unixhttp

STAMP = "/var/lib/apt/periodic/update-success-stamp"
LISTS = "/var/lib/apt/lists"
STATUS = "/var/lib/dpkg/status"
SNAPD = "/run/snapd.socket"
SNAPS = "/var/lib/snapd/snaps"
HISTORY = "/var/lib/fwupd/pending.db"       # fwupd writes every update it makes into it
_FOR, _AGAIN = 600, 60                      # seconds an answer of snapd and fwupd holds, and when one did not answer
_apt: tuple | None = None                   # (what it was read from, rows)
_running: tuple | None = None               # (what it reads, its task)
_others: tuple[tuple, float, list, list] | None = None     # (when snapd and fwupd wrote, until when, snap, firmware)


def forget() -> None:
    """For tests."""
    global _apt, _running, _others
    _apt = _running = _others = None


def _mtime(path: str) -> float:
    try:
        return os.stat(path).st_mtime
    except OSError:
        return 0.0


async def _dry_run(ctx, seen: tuple) -> list[dict]:
    global _apt
    rc, out, err = await ctx.run(packages.simulate_argv("upgrade", []), env=packages.ENV, timeout=100)
    if rc != 0:
        why = next((line[3:] for line in err.splitlines() if line.startswith("E: ")), "")
        raise VpcError("failed", f"apt could not say what would be upgraded. {mask.command(why)}".strip()[:200])
    rows = [{"name": name, "from": old or None, "to": new, "security": "-security" in source}
            for name, old, new, source in packages.parse(out)[0]]
    _apt = (seen, rows)
    return rows


async def _packages(ctx) -> list[dict]:
    """One dry run for everybody, in a task of its own: the reader is given up after 30 s, the work is not."""
    global _running
    seen = (_mtime(LISTS), _mtime(STATUS))
    if _apt and _apt[0] == seen:
        return _apt[1]
    if not _running or _running[0] != seen or _running[1].done():
        task = asyncio.ensure_future(_dry_run(ctx, seen))
        task.add_done_callback(lambda done: done.cancelled() or done.exception())    # perhaps nobody waits any more
        _running = (seen, task)
    return await asyncio.shield(_running[1])


async def _snaps(ctx) -> list[dict] | None:
    """None: snapd did not answer, as while the PC has no network. Without snapd there are none."""
    try:
        found = await asyncio.to_thread(unixhttp.get_json, SNAPD, "/v2/find?select=refresh", 15)
    except FileNotFoundError:
        return []
    except (OSError, ValueError):
        return None
    return [{"name": s["name"], "version": s.get("version", "")} for s in found.get("result") or []]


async def _firmware(ctx) -> list[dict] | None:
    try:
        _, out, _ = await ctx.run(["fwupdmgr", "get-updates", "--json"], timeout=15)
        devices = json.loads(out).get("Devices") or []
    except (VpcError, ValueError, AttributeError) as error:
        return [] if getattr(error, "code", "") == "not_supported" else None
    return [{"device": d["DeviceId"], "name": d.get("Name", ""), "from": d.get("Version", ""),
             "to": d["Releases"][0].get("Version", "")} for d in devices if d.get("Releases")]


async def _rest(ctx) -> tuple[list, list]:
    global _others
    seen = (_mtime(SNAPS), _mtime(HISTORY))
    if not _others or _others[0] != seen or time.monotonic() >= _others[1]:
        snap, firmware = await asyncio.gather(_snaps(ctx), _firmware(ctx))
        holds = _AGAIN if snap is None or firmware is None else _FOR
        _others = (seen, time.monotonic() + holds, snap or [], firmware or [])
    return _others[2], _others[3]


async def _automatic(ctx) -> bool:
    """The value is how often: days, also as `12h`, or `always`. Only 0 is off, as in apt's own daily script."""
    rc, out, _ = await ctx.run(["apt-config", "dump", "APT::Periodic::Unattended-Upgrade"], timeout=15)
    value = re.search(r'Unattended-Upgrade "([^"]*)"', out)
    return rc == 0 and value is not None and value[1] not in ("", "0")


async def read(ctx, args) -> dict:
    apt, (snap, firmware), auto = await asyncio.gather(_packages(ctx), _rest(ctx), _automatic(ctx))
    listed = _mtime(STAMP) or _mtime(LISTS)
    return {"apt": apt, "snap": snap, "firmware": firmware, "reboot_required": identity.reboot_required(),
            "auto": auto, "listed_at": int(listed)}
