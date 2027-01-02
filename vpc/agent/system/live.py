"""The topic `live`, once a second: load, memory, disks, network, graphics units (contracts 10.4). All of it comes from
/proc, /sys and the NVIDIA library: no program is started. It blocks, so it runs in a thread."""
import asyncio
import os
import re
import time

from . import gpu, sysfs
from .sampler import Sampler

_CPU_LINE = re.compile(r"^cpu(\d*)\s+(.*)$", re.M)
_SECTOR = 512
_CPU_NAMES = ("k10temp", "zenpower", "coretemp")          # by name, never by hwmonN
_CPU_LABELS = ("Tctl", "Tdie", "Package id 0")


def _cpu_times() -> list[tuple[int, int]]:
    """(all, idle) for the whole and for each core. Guest time is inside user already, so eight fields count."""
    found = []
    for _, fields in _CPU_LINE.findall(sysfs.text(sysfs.proc("stat"), "")):
        values = [int(v) for v in fields.split()[:8]]
        found.append((sum(values), sum(values[3:5])))
    return found


def _disk_bytes() -> tuple[int, int]:
    """Read and written by whole disks: a partition would count twice, a loop or ram disk is no disk."""
    read = written = 0
    for line in sysfs.text(sysfs.proc("diskstats"), "").splitlines():
        fields = line.split()
        if len(fields) > 9 and _is_disk(fields[2]):
            read += int(fields[5]) * _SECTOR
            written += int(fields[9]) * _SECTOR
    return read, written


def _is_disk(name: str) -> bool:
    return os.path.isdir(sysfs.under_sys("block", name, "device"))


def _net_bytes() -> tuple[int, int]:
    """Of the ports that are hardware: a bridge of Docker or a tunnel would count the same bytes again. One read of
    /proc/net/dev asks each driver once; the two files of /sys would ask twice, 7 ms each for girni's server port."""
    rx = tx = 0
    for line in sysfs.text(sysfs.proc("net/dev"), "").splitlines():
        port, colon, counters = line.partition(":")
        fields = counters.split()
        if colon and len(fields) > 8 and os.path.isdir(sysfs.under_sys("class/net", port.strip(), "device")):
            rx += int(fields[0])
            tx += int(fields[8])
    return rx, tx


def _take():
    return _cpu_times(), _disk_bytes(), _net_bytes()


def _share(before: tuple[int, int], now: tuple[int, int]) -> float:
    total = now[0] - before[0]
    return round(min(max(100 * (1 - (now[1] - before[1]) / total), 0), 100), 1) if total > 0 else 0.0


def _rates(before, now, seconds: float) -> dict:
    cpus = [_share(a, b) for a, b in zip(before[0], now[0])]
    per = [max(0, round((b - a) / seconds)) for a, b in zip(before[1] + before[2], now[1] + now[2])]
    return {"pct": cpus[0] if cpus else 0.0, "cores": cpus[1:], "disk": {"read_bps": per[0], "write_bps": per[1]},
            "net": {"rx_bps": per[2], "tx_bps": per[3]}}


def sampler(clock=None, sleep=None) -> Sampler:
    return Sampler(_take, _rates, **({"clock": clock, "sleep": sleep} if clock else {}))


SAMPLER = sampler()


_MHZ_FOR = 4                # seconds: the figure of each core asks that core, and on 64 of them that adds up
_clock_speed: tuple[str, float, int | None] | None = None       # (the folder, when, MHz)


def _mhz() -> int | None:
    global _clock_speed
    base = sysfs.under_sys("devices/system/cpu")
    if not _clock_speed or _clock_speed[0] != base or time.monotonic() - _clock_speed[1] >= _MHZ_FOR:
        found = [sysfs.number(f"{base}/{cpu}/cpufreq/scaling_cur_freq") for cpu in sysfs.listing(base)
                 if re.fullmatch(r"cpu\d+", cpu)]
        known = [f for f in found if f]
        _clock_speed = (base, time.monotonic(), round(sum(known) / len(known) / 1000) if known else None)
    return _clock_speed[2]


def cpu_temp() -> float | None:
    """The hottest package: `Tctl` of an AMD, `Package id N` of an Intel."""
    found = []
    for folder, name in sysfs.hwmons():
        if name in _CPU_NAMES:
            sensors = sysfs.degrees(folder)
            named = [c for label, c in sensors if label in _CPU_LABELS or label.startswith("Package id")]
            found += named or [c for _, c in sensors[:1]]
    return max(found, default=None)


def meminfo() -> dict[str, int]:
    """The fields of /proc/meminfo in bytes."""
    found = {}
    for line in sysfs.text(sysfs.proc("meminfo"), "").splitlines():
        name, _, rest = line.partition(":")
        if rest.split():
            found[name] = int(rest.split()[0]) * 1024
    return found


def _memory() -> dict:
    info = meminfo()
    total, swap = info.get("MemTotal", 0), info.get("SwapTotal", 0)
    pressure = re.search(r"^some avg10=([\d.]+)", sysfs.text(sysfs.proc("pressure/memory"), ""), re.M)
    return {"total": total, "used": total - info.get("MemAvailable", total), "swap_total": swap,
            "swap_used": swap - info.get("SwapFree", swap), "pressure": float(pressure[1]) if pressure else None}


def read() -> dict:
    rates = SAMPLER.read()
    load = sysfs.text(sysfs.proc("loadavg"), "").split()[:3]
    uptime = sysfs.text(sysfs.proc("uptime"), "0").split()
    return {"cpu": {"pct": rates["pct"], "cores": rates["cores"], "mhz": _mhz(), "load": [float(v) for v in load],
                    "temp_c": cpu_temp()},
            "mem": _memory(), "gpu": gpu.nvidia() + gpu.amd(), "disk": rates["disk"], "net": rates["net"],
            "uptime_s": int(float(uptime[0])) if uptime else 0}


async def topic(ctx, args) -> dict:
    return await asyncio.to_thread(read)
