"""Two clocks. now() never goes back: it runs on with the PC's uptime when somebody sets the clock, and after a
restart it starts at the latest time that was ever written down. Every lock, limit and end of a right counts on it.
wall() is the time of day, for what is shown and for what others compare with their own clock."""
import ctypes
import time

FAR = 30 * 86400                        # a start so long after the last time written down may be a wrong clock


def kernel_synced() -> bool:
    """Whether a time server steers the kernel's clock. It says no before the first answer and after somebody has
    set the clock by hand (adjtimex with modes 0 only reads; 5 is TIME_ERROR)."""
    timex = ctypes.create_string_buffer(512)
    return ctypes.CDLL(None).adjtimex(timex) not in (-1, 5)


class Clock:
    def __init__(self, offset_file: str | None = None, synced=kernel_synced, told: bool = True):
        self._file = offset_file
        self._synced = synced if offset_file is None else lambda: False
        self._told = offset_file is not None and told   # test mode: a time server has answered, unless this says no
        self._base, self._ticks0, self._last = 0.0, 0.0, 0.0
        self._unanswered = True         # no time server has answered since the start
        self.lead = 0.0                 # how far now() was ahead of a time of day that is right
        self.start(0)

    def _offset(self) -> float:
        """Test mode only (contracts 2): a file with the seconds to add."""
        if self._file is None:
            return 0.0
        try:
            with open(self._file) as file:
                return float(file.read() or 0)
        except (OSError, ValueError):
            return 0.0

    def _ticks(self) -> float:
        return time.clock_gettime(time.CLOCK_BOOTTIME) + self._offset()

    def wall(self) -> float:
        return time.time() + self._offset()

    def start(self, saved: float) -> None:
        """A PC whose clock comes up months ahead would end every pairing for good, and now() cannot go back. So it
        goes on at the time written down until a time server has said that so much time has passed."""
        wall = self.wall()
        doubt = bool(saved) and wall - saved > FAR and not self._synced()
        self._base, self._ticks0 = saved if doubt else max(wall, saved), self._ticks()
        self._last = self._base

    def now(self) -> float:
        self._last = max(self._last, self._base + self._ticks() - self._ticks0)
        return self._last

    def to_wall(self, moment: float) -> int:
        """A moment of now() as a time of day, for the app."""
        return round(self.wall() + moment - self.now())

    def signed(self) -> float:
        """What the age of a date is measured against that somebody else signed. A clock that was set back must not
        make old proofs fresh; a clock that a time server put right may go back."""
        return self.wall() if self._synced() else max(self.wall(), self.now() - self.lead)

    def synced(self) -> bool:
        """Whether a time server has set the clock, so that its time of day can be held against another PC's."""
        return self._told or self._synced()

    def look(self) -> None:
        """Once a second: whether a time server has put the time of day right."""
        if not self._synced():
            return
        if self._unanswered:            # once a start, and only forward: later jumps end no wait early
            self._unanswered = False
            self._base += max(0.0, self.wall() - self.now())
        self.trust()

    def trust(self) -> None:
        """Root at the PC did something that lets somebody in: the time of day it has now is taken as right."""
        self.lead = max(0.0, self.now() - self.wall())
