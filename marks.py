"""The mark of a button that does something after a question (contracts 26.4): it says `ok` once, within 60 s, for that button only.

In memory only: after a restart the question is drawn again.
"""
from __future__ import annotations

import base64
import os
import time

GOOD = USED = 60    # seconds a mark is good for, and for which a second tap is named "used"


def boottime() -> float:
    """A monotonic clock that also counts the time a PC slept, so that a laptop has old marks after it."""
    clock = getattr(time, "CLOCK_BOOTTIME", None)
    return time.monotonic() if clock is None else time.clock_gettime(clock)


class Marks:
    def __init__(self, clock=boottime):
        self.clock = clock
        self.kept: dict[str, list] = {}     # mark -> [what it is bound to, until when, used]

    def new(self, *bound: str) -> str:
        now = self.clock()
        for mark, (_, until, _used) in list(self.kept.items()):
            if now > until:
                del self.kept[mark]
        mark = base64.urlsafe_b64encode(os.urandom(6)).decode()
        self.kept[mark] = [bound, now + GOOD, False]
        return mark

    def take(self, mark: str, *bound: str) -> str:
        kept, now = self.kept.get(mark), self.clock()
        if kept is None or kept[0] != bound or now > kept[1]:
            return "unknown"
        if kept[2]:
            return "used"
        kept[1], kept[2] = now + USED, True
        return "ok"


MARKS = Marks()
