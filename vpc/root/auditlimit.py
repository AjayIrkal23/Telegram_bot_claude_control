"""How many lines of one kind the audit log takes in a span of time (audit.py)."""
import os
from pathlib import Path


class Limit:
    """At most `most` lines within `span` seconds. What is above is counted, and the count lies in `kept`, so that one
    line can still say it after a stop of vpc-root."""

    def __init__(self, kept: Path, most: int, span: int, clock):
        self.kept, self.most, self.span, self.clock = kept, most, span, clock
        self._times: list[float] = []       # when the lines of the last `span` seconds were written
        self._said = float("-inf")          # when a count was last given out
        try:
            count, self.ev = kept.read_text().split()
            self.count = int(count)
        except (OSError, ValueError):
            self.count, self.ev = 0, ""     # ev: that of the last line that was left out

    def takes(self, ev: str) -> bool:
        """Whether one more line may be written now. One that may not is counted."""
        now = self.clock.now()
        self._times = [t for t in self._times if now - t < self.span]
        if len(self._times) < self.most:
            self._times.append(now)
            return True
        self._note(self.count + 1, ev)
        return False

    def owed(self) -> int:
        """The count to write now; 0 while there is nothing to say or no room for that line, and at most once a span:
        in a flood that goes on, one line after another ages out."""
        now = self.clock.now()
        if not self.count or now - self._said < self.span or self._times and now - self._times[0] < self.span:
            return 0
        count, self._said = self.count, now
        self._note(0, self.ev)
        return count

    def _note(self, count: int, ev: str) -> None:
        self.count, self.ev = count, ev
        new = self.kept.with_name(self.kept.name + ".new")
        try:
            new.write_text(f"{count} {ev}")
            os.replace(new, self.kept)      # a full disk or a stop must not leave the file empty
        except OSError:
            pass                            # it stays in memory
