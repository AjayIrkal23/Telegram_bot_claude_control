"""The topic `slow`, every 10 s: disks, temperatures, fans, health of the disks, the board of a server, the Claude
sessions. The health (10 minutes) and the board come from vpc-root, because they need root."""
import asyncio
import os
import re
import time

from ..context import VpcError
from . import course, sysfs

REAL = frozenset(("ext2", "ext3", "ext4", "xfs", "btrfs", "vfat", "exfat", "ntfs", "ntfs3", "fuseblk"))
BOARD = "/dev/ipmi0"
statvfs = os.statvfs
_HEALTH = 600                           # seconds between two reads of the health of the disks
_PANES = ["list-panes", "-a", "-F", "#{session_name} #{pane_dead}"]
_health: tuple[float, list] | None = None


def forget() -> None:
    """For tests: the health is read anew."""
    global _health
    _health = None


def disks(stat=None) -> list[dict]:
    """One row for each device of a kind that is a disk: a snap is always full, an overlay repeats the disk, and a
    network drive that has died would hang. The shortest path of a device stands for it."""
    stat = stat or statvfs
    found: dict[str, tuple[str, str]] = {}
    for line in sysfs.text(sysfs.proc("mounts"), "").splitlines():
        fields = line.split()
        if len(fields) > 2 and fields[2] in REAL:
            mount = re.sub(r"\\([0-7]{3})", lambda m: chr(int(m[1], 8)), fields[1])
            if fields[0] not in found or len(mount) < len(found[fields[0]][0]):
                found[fields[0]] = (mount, fields[2])
    rows = []
    for mount, kind in sorted(found.values()):
        try:
            v = stat(mount)
        except OSError:
            continue
        rows.append({"mount": mount, "fs": kind, "total": v.f_blocks * v.f_frsize,
                     "used": (v.f_blocks - v.f_bfree) * v.f_frsize, "avail": v.f_bavail * v.f_frsize})
    return rows


_PREFIX = {"k10temp": "CPU", "coretemp": "CPU", "zenpower": "CPU", "nvme": "NVMe", "amdgpu": "GPU"}


def _sensors() -> tuple[list, list]:
    """(temperatures, fans) of the chips that the kernel knows. The unit of a graphics card has its own row there."""
    temps, fans = [], []
    for folder, chip in sysfs.hwmons():
        prefix = _PREFIX.get(chip, chip)
        for label, value in sysfs.degrees(folder):
            temps.append({"label": f"{prefix} {label}".strip(), "c": value})
        for entry in sysfs.listing(folder):
            if entry.startswith("fan") and entry.endswith("_input"):
                rpm = sysfs.number(f"{folder}/{entry}")
                if rpm is not None:
                    fans.append({"label": sysfs.text(f"{folder}/{entry[:-6]}_label") or prefix, "rpm": rpm})
    return temps, fans


async def _smart(ctx) -> list:
    global _health
    if _health and time.monotonic() - _health[0] < _HEALTH:
        return _health[1]
    try:
        rows = await ctx.root.read("smart")
    except VpcError:
        return []
    _health = (time.monotonic(), rows)
    return rows


async def _board(ctx) -> dict | None:
    if not os.path.exists(BOARD):
        return None
    try:
        return await ctx.root.read("bmc")
    except VpcError:
        return None


async def _claude(ctx) -> int:
    name = os.environ.get("CLAUDE_RC_SOCKET") or "claude-rc"        # the socket of the bot's sessions.py
    try:
        rc, out, _ = await ctx.run(["tmux", "-L", name, *_PANES], timeout=5)
    except VpcError:
        return 0
    if rc != 0:
        return 0
    # only `rc-*` are sessions of Claude, as in the bot's list_sessions: auth-login and auth-github are waiting logins
    return sum(line.startswith("rc-") and line.split()[-1] == "0" for line in out.splitlines())


async def read(ctx, args) -> dict:
    (found, (temps, fans)), smart, board, claude = await asyncio.gather(
        asyncio.to_thread(lambda: (disks(), _sensors())), _smart(ctx), _board(ctx), _claude(ctx))
    data = {"disks": found, "temps": temps, "fans": fans, "smart": smart, "claude_sessions": claude,
            "course": course.read()}
    if board:
        data["temps"] = temps + board["temps"]
        data["fans"] = fans + board["fans"]
        if board["power_w"] is not None:
            data["power_w"] = board["power_w"]
    return data
