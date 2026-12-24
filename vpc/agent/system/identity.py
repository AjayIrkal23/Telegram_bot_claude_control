"""The topic `identity`: what this PC is. The app reads it every 20 s to notice a dead line, so it stays cheap."""
import asyncio
import os
import re
import time
from functools import lru_cache

from .. import env
from . import gpu, live, sysfs

REBOOT = "/var/run/reboot-required"


def reboot_required() -> list[str]:
    """The packages that wait for a restart; "the system" when the flag names none."""
    if not os.path.exists(REBOOT):
        return []
    names = (sysfs.text(f"{REBOOT}.pkgs", "")).split()
    return list(dict.fromkeys(names)) or ["the system"]


@lru_cache(1)
def _fixed(proc: str) -> tuple[str, str]:
    model = re.search(r"^model name\s*:\s*(.+)$", sysfs.text(f"{proc}/cpuinfo", ""), re.M)
    return env.os_name(), model[1] if model else ""


def _read() -> dict:
    name, cpu = _fixed(sysfs.PROC)
    uptime = sysfs.text(sysfs.proc("uptime"), "0").split()
    return {"os": name, "kernel": os.uname().release, "cpu": cpu, "threads": os.cpu_count() or 1,
            "ram_total": live.meminfo().get("MemTotal", 0), "gpus": gpu.names(),
            "boot_at": round(time.time() - float(uptime[0] if uptime else 0)), "reboot_required": reboot_required()}


async def read(ctx, args) -> dict:
    return await asyncio.to_thread(_read)
