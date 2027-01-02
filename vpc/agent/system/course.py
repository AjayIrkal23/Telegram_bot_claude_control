"""The processor's load of the last ten minutes, one value each 6 s, so that the curve of the overview is full when the
page is opened. The only thing of this area that runs without a viewer: one read of /proc/stat at each step."""
from collections import deque

from . import live

STEP, ROOM = 6, 100
_kept: deque[float] = deque(maxlen=ROOM)


async def keep(sleep) -> None:
    _kept.clear()
    before = live._cpu_times()
    while True:
        await sleep(STEP)
        now = live._cpu_times()
        if before and now:
            _kept.append(live._share(before[0], now[0]))
        before = now


def read() -> list[float]:
    """Oldest first."""
    return list(_kept)
