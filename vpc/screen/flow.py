"""How much may be on its way to one viewer (contracts 14.2). Pictures that nobody has acknowledged count; the time
until the acknowledgement says how long the line is and whether something piles up on it."""
import collections
import math
from dataclasses import dataclass

LEAST, MOST = 2, 16                             # pictures on their way
UNKNOWN = 4                                     # the same before the first answer that says something
FLOOR = 300                                     # kbit/s
SLOW, FAST = 0.150, 0.050                       # seconds above the shortest round trip
MEMORY = 30                                     # seconds that the shortest round trip is remembered
GOOD = 3                                        # seconds without a delay before more is tried
SPAN = 2                                        # seconds over which the line is measured


@dataclass
class Sent:
    when: float
    size: int
    key: bool
    tells: bool                                 # whether its delay says how the line is


class Flow:
    def __init__(self, clock, fps: int, kbit: int):
        self._clock, self.fps, self.asked = clock, fps, kbit
        self._way: collections.OrderedDict = collections.OrderedDict()      # seq -> Sent
        self._trips: collections.deque = collections.deque()                # (when, seconds), growing seconds
        self._took: collections.deque = collections.deque()                 # (when, bytes, more behind it) that arrived
        self.another_line()

    def another_line(self) -> None:
        """Nothing is known about this one, also not that it is weak."""
        self.lost()
        self._trips.clear()
        self._took.clear()
        self.kbit, self._changed = float(self.asked), self._clock()
        self._good_since: float | None = None
        self._pairs: list[float] = []           # what the first pictures say about the line, in kbit/s
        self._before: tuple | None = None       # (sent, arrived) of the picture before

    @property
    def trip(self) -> float | None:
        """The shortest round trip of the last 30 s, with the drawing in the app."""
        return self._trips[0][1] if self._trips else None

    @property
    def window(self) -> int:
        if self.trip is None:
            return UNKNOWN
        return max(LEAST, min(MOST, math.ceil(self.trip * self.fps) + 1))

    @property
    def full(self) -> bool:
        """Too many pictures, or too many bytes: what piled up while the line was better has to go first."""
        if len(self._way) < LEAST:
            return False
        fits = self.kbit * 125 * ((self.trip or 1.0) + SLOW)
        return len(self._way) >= self.window or sum(one.size for one in self._way.values() if not one.key) > fits

    def sent(self, seq: int, size: int, key: bool = False) -> None:
        """A key frame takes its time on every line, and so does what leaves right behind it."""
        behind = any(one.key for one in self._way.values())
        self._way[seq] = Sent(self._clock(), size, key, not key and not behind)

    def lost(self) -> None:
        """The app starts afresh (new decoder): what is on its way will not be acknowledged."""
        self._way.clear()

    @property
    def waits(self) -> float:
        """Seconds since the oldest picture left that nobody has acknowledged."""
        return self._clock() - next(iter(self._way.values())).when if self._way else 0.0

    def ask(self, fps: int, kbit: int) -> None:
        """What the app wants now. A line that was too weak a moment ago does not get better by asking."""
        free = self.kbit >= self.asked
        self.fps, self.asked = fps, kbit
        self.kbit = float(kbit) if free else min(self.kbit, float(kbit))

    def ack(self, seq: int) -> bool:
        """Everything up to seq has been drawn. True when the bit rate has changed."""
        now, mine = self._clock(), self._way.get(seq)
        done = [self._way.pop(one) for one in [one for one in self._way if one <= seq]]
        if mine is None:                        # a second answer, or one from before a fresh start
            return False
        self._took.append((now, sum(one.size for one in done), bool(self._way)))
        weak, self._before = self._weak(mine, now), (mine.when, now)
        while self._took[0][0] < now - SPAN:
            self._took.popleft()
        if weak or not mine.tells:
            return weak
        delay = now - mine.when
        while self._trips and self._trips[-1][1] >= delay:
            self._trips.pop()
        self._trips.append((now, delay))
        while self._trips[0][0] < now - MEMORY:
            self._trips.popleft()
        return self._judge(now, delay)

    def _carried(self) -> float:
        """kbit/s that arrive while pictures pile up: that is all the line can do. Infinite when it had time left."""
        span = self._took[-1][0] - self._took[0][0]
        filled = span >= 0.5 and all(more for _, _, more in self._took)
        return sum(size for _, size, _ in list(self._took)[1:]) / 125 / span if filled else math.inf

    def _large(self) -> bool:
        """Small pictures (somebody types) say nothing about the line, and fewer bits would only blur them."""
        sizes = [size for _, size, _ in self._took][1:]
        return bool(sizes) and sum(sizes) / len(sizes) >= 0.25 * self.kbit * 125 / self.fps

    def _weak(self, mine: Sent, now: float) -> bool:
        """Whether the line is weak from its first moment on. Its round trip is not known then, only that of its queue.
        But pictures that leave one behind the other arrive further apart, as far as the line needs for each."""
        if self._before is None or len(self._pairs) == 3 or mine.size < 0.25 * self.kbit * 125 / self.fps:
            return False
        left, came = mine.when - self._before[0], now - self._before[1]
        slower = came > 2 * left + 0.02 and mine.when < self._before[1]
        self._pairs.append(mine.size / 125 / came if slower else math.inf)
        rate = sorted(self._pairs)[1] if len(self._pairs) == 3 else math.inf
        if rate > 0.75 * self.kbit:
            return False
        self.kbit, self._changed = max(min(FLOOR, self.asked), rate * 0.8), now
        return True

    def _judge(self, now: float, delay: float) -> bool:
        over, before = delay - self.trip, self.kbit
        if over >= FAST:
            self._good_since = None
        elif self._good_since is None:
            self._good_since = now
        elif now - self._good_since >= GOOD:
            self.kbit, self._good_since = min(self.asked, self.kbit * 1.15), now
        shown = now - self._changed >= max(1.0, delay)          # the last step has to show first
        if over > SLOW and shown and self._large():
            self.kbit = max(min(FLOOR, self.asked), min(self.kbit * 0.7, self._carried() * 0.8))
            self._changed = now
        return self.kbit != before
