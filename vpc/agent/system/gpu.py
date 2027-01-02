"""The graphics units: NVIDIA cards through libnvidia-ml (no program, no package), an AMD unit from sysfs. When the
NVIDIA library does not load or answer, its cards are missing and the rest of the figures stand."""
import ctypes
import logging
import re
import subprocess
import threading
import time
from ctypes import byref, c_uint, c_ulonglong, c_void_p
from functools import lru_cache

from . import sysfs

log = logging.getLogger("vpc.agent")
_RETRY = 60                             # seconds before a driver that did not load is tried again
_STEADY = 4                             # temperature, power, fan and the programs: they cost milliseconds on big cards
_PROCS = 512                            # programs on one card: NVML gives none of them when they do not all fit
_GONE = 2**64 - 1                       # NVML_VALUE_NOT_AVAILABLE


class _Util(ctypes.Structure):
    _fields_ = [("gpu", c_uint), ("memory", c_uint)]


class _Memory(ctypes.Structure):
    _fields_ = [("total", c_ulonglong), ("free", c_ulonglong), ("used", c_ulonglong)]


class _Memory2(ctypes.Structure):
    _fields_ = [("version", c_uint), ("total", c_ulonglong), ("reserved", c_ulonglong), ("free", c_ulonglong),
                ("used", c_ulonglong)]


class _Proc(ctypes.Structure):
    _fields_ = [("pid", c_uint), ("used", c_ulonglong), ("gi", c_uint), ("ci", c_uint)]


class Nvml:
    def __init__(self, load=lambda: ctypes.CDLL("libnvidia-ml.so.1"), clock=time.monotonic):
        self.load, self.clock = load, clock
        self._lib, self._handles, self._failed, self._steady = None, [], -_RETRY, {}
        self._lock = threading.Lock()

    def _open(self) -> list:
        if self._lib:
            return self._handles
        if self.clock() - self._failed < _RETRY:
            return []
        try:
            lib = self.load()
            count = c_uint()
            if lib.nvmlInit_v2() or lib.nvmlDeviceGetCount_v2(byref(count)):
                raise OSError("NVML did not start")
            handles = []
            for i in range(count.value):
                handle = c_void_p()
                if not lib.nvmlDeviceGetHandleByIndex_v2(i, byref(handle)):
                    handles.append(handle)
        except (OSError, AttributeError) as error:
            self._failed = self.clock()
            log.info("no NVIDIA figures (%s)", error)
            return []
        self._lib, self._handles = lib, handles
        return handles

    def _one(self, call: str, handle, *first):
        """A figure that is one number, None where the card does not have it."""
        value = c_uint()
        return None if getattr(self._lib, call)(handle, *first, byref(value)) else value.value

    def _name(self, handle) -> str:
        text = ctypes.create_string_buffer(96)
        return "NVIDIA" if self._lib.nvmlDeviceGetName(handle, text, 96) else text.value.decode("utf-8", "replace")

    def _memory(self, handle) -> tuple[int | None, int | None]:
        if call := getattr(self._lib, "nvmlDeviceGetMemoryInfo_v2", None):
            memory = _Memory2(version=ctypes.sizeof(_Memory2) | 2 << 24)
            if not call(handle, byref(memory)):
                return memory.used, memory.total
        memory = _Memory()
        if self._lib.nvmlDeviceGetMemoryInfo(handle, byref(memory)):
            return None, None
        return memory.used, memory.total

    def _procs(self, handle) -> list[dict]:
        """Every program on the card, one row a pid: a game may stand in both lists."""
        found: dict[int, int | None] = {}
        for kind in ("Compute", "Graphics"):
            call = f"nvmlDeviceGet{kind}RunningProcesses"
            # `_v3` since driver 510; the `_v2` of older ones fills the same rows
            ask = getattr(self._lib, f"{call}_v3", None) or getattr(self._lib, f"{call}_v2", None)
            count, rows = c_uint(_PROCS), (_Proc * _PROCS)()
            if not ask or ask(handle, byref(count), rows):
                continue
            for row in rows[:count.value]:
                used = None if row.used == _GONE else row.used
                if row.pid not in found or (used or 0) > (found[row.pid] or 0):
                    found[row.pid] = used
        return [{"pid": pid, "name": sysfs.text(sysfs.proc(pid, "comm"), "?"), "mem": mem}
                for pid, mem in sorted(found.items(), key=lambda kv: -(kv[1] or 0))]

    def read(self) -> list[dict]:
        with self._lock:
            rows = []
            for i, handle in enumerate(self._open()):
                util = _Util()
                used, total = self._memory(handle)
                slow = self._steady.get(i)
                if not slow or self.clock() - slow[0] >= _STEADY:
                    mw = self._one("nvmlDeviceGetPowerUsage", handle)
                    slow = self._steady[i] = (self.clock(), {
                        "temp_c": self._one("nvmlDeviceGetTemperature", handle, 0),
                        "watts": None if mw is None else round(mw / 1000, 1),
                        "fan_pct": self._one("nvmlDeviceGetFanSpeed", handle), "procs": self._procs(handle)})
                busy = None if self._lib.nvmlDeviceGetUtilizationRates(handle, byref(util)) else util.gpu
                rows.append({"name": self._name(handle), "util": busy, "mem_used": used, "mem_total": total,
                             **slow[1]})
            return rows

    def names(self) -> list[str]:
        with self._lock:
            return [self._name(handle) for handle in self._open()]


NVML = Nvml()


def nvidia() -> list[dict]:
    return NVML.read()


def _amd_cards() -> list[str]:
    base = sysfs.under_sys("class/drm")
    return [f"{base}/{card}/device" for card in sysfs.listing(base)
            if card.startswith("card") and card[4:].isdigit()
            and sysfs.text(f"{base}/{card}/device/vendor", "") == "0x1002"]


def amd() -> list[dict]:
    rows = []
    for device in _amd_cards():
        sensors = next((folder for folder, _ in sysfs.hwmons(f"{device}/hwmon")), None)
        watts = pwm = None
        if sensors:                                     # µW; an APU calls its power `input`, a card `average`
            watts = sysfs.number(f"{sensors}/power1_average") or sysfs.number(f"{sensors}/power1_input")
            pwm = sysfs.number(f"{sensors}/pwm1")
        temps = sysfs.degrees(sensors) if sensors else []
        rows.append({"name": sysfs.text(f"{device}/product_name") or "AMD Radeon graphics",
                     "util": sysfs.number(f"{device}/gpu_busy_percent"),
                     "mem_used": sysfs.number(f"{device}/mem_info_vram_used"),
                     "mem_total": sysfs.number(f"{device}/mem_info_vram_total"),
                     "temp_c": temps[0][1] if temps else None,
                     "watts": None if watts is None else round(watts / 1e6, 1),
                     "fan_pct": None if pwm is None else round(100 * pwm / 255)})
    return rows


@lru_cache(1)
def _pci() -> list[str]:
    """What neither libnvidia-ml nor sysfs names: an Intel unit, a virtual card. Kept, because `identity` is read every
    20 s; a call that fails is not."""
    out = subprocess.run(["lspci"], capture_output=True, text=True, errors="replace", timeout=10, check=True).stdout
    return re.findall(r"(?:VGA compatible|3D|Display) controller: (.+?)(?: \(rev \w+\))?$", out, re.M)


def names() -> list[str]:
    if found := NVML.names() + [row["name"] for row in amd()]:
        return found
    try:
        return _pci()
    except (OSError, subprocess.SubprocessError):
        return []
