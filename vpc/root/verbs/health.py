"""The reads `smart` and `bmc` (contracts 8): the health page of NVMe disks, the board of a server. Both only look."""
import asyncio
import ctypes
import fcntl
import os
import re
import struct
from weakref import WeakKeyDictionary

from vpc.common.protocol import VpcError

from .common import out

DEV, BOARD = "/dev", "/dev/ipmi0"
_PASS_THROUGH = 0xC0484E41              # NVME_IOCTL_ADMIN_CMD
# struct nvme_passthru_cmd: opcode, nsid, address of the answer, its length, cdw10; the rest stays 0
_LAYOUT = "<B3xI16xQ4xII28x"
_PAGE = 512
_ASKED: WeakKeyDictionary = WeakKeyDictionary()         # vpc-root -> (when, the task that asks the board)
_KEPT = 30


def command(address: int) -> bytearray:
    """Get Log Page, log 2, for the whole disk."""
    return bytearray(struct.pack(_LAYOUT, 2, 0xFFFFFFFF, address, _PAGE, 0x02 | 127 << 16))


def fields(data: bytes) -> tuple:
    return struct.unpack(_LAYOUT, data)


def _disk(name: str) -> dict | None:
    page = ctypes.create_string_buffer(_PAGE)
    try:
        with open(f"{DEV}/{name}", "rb", 0) as file:
            if fcntl.ioctl(file, _PASS_THROUGH, command(ctypes.addressof(page))) != 0:
                return None
    except OSError:
        return None                                     # no NVMe disk, or it does not answer: no row
    raw = page.raw
    return {"dev": name, "used_pct": raw[5], "spare_pct": raw[3],
            "media_errors": int.from_bytes(raw[160:176], "little"), "warning": raw[0] != 0}


async def smart(rctx) -> list[dict]:
    def look() -> list[dict]:
        names = sorted(name for name in os.listdir(DEV) if re.fullmatch(r"nvme\d+", name))
        return [row for name in names if (row := _disk(name))]
    return await asyncio.to_thread(look)


def _sensors(text: str, unit: str) -> list[tuple[str, float]]:
    """`name | number | state | place | value unit`; a sensor that is off says something else and is left out."""
    found = []
    for line in text.splitlines():
        parts = [part.strip() for part in line.split("|")]
        value = re.fullmatch(rf"(-?[\d.]+) {unit}", parts[-1])
        if len(parts) == 5 and value:
            found.append((parts[0], round(float(value[1]))))
    return found


async def _ask(rctx) -> dict:
    power = re.search(r"Instantaneous power reading:\s+(\d+) Watts",
                      await out(rctx, ["ipmitool", "dcmi", "power", "reading"], timeout=20))
    fans = await out(rctx, ["ipmitool", "sdr", "type", "Fan"], timeout=20)
    temps = await out(rctx, ["ipmitool", "sdr", "type", "Temperature"], timeout=20)
    return {"power_w": int(power[1]) if power else None,
            "fans": [{"label": label, "rpm": value} for label, value in _sensors(fans, "RPM")],
            "temps": [{"label": label, "c": value} for label, value in _sensors(temps, "degrees C")]}


async def bmc(rctx) -> dict:
    """It takes 4.6 s, so an answer holds for 30 s, and whoever comes meanwhile waits for the same one, however long a
    busy board takes: asked by two at once it would only get slower."""
    if not os.path.exists(BOARD):
        raise VpcError("not_supported", f"{rctx.config.pc} has no board controller.")
    when, task = _ASKED.get(rctx.core, (0, None))
    if not task or (task.done() and (rctx.clock.now() - when > _KEPT or task.cancelled() or task.exception())):
        task = rctx.core.spawn(_ask(rctx))
        _ASKED[rctx.core] = (rctx.clock.now(), task)
    return await asyncio.shield(task)
