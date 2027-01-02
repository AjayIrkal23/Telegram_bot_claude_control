"""What one direction of a speed test carried, and what else used the line meanwhile. `used()` gives the port's own
counters (received, sent), or None where there are none to read."""
import asyncio

# TCP, IP and Ethernet headers on top of what the test carries: about 5 % with IPv4 or IPv6 and full packets
HEADERS = 1.08


class Meter:
    def __init__(self, warm: float, seconds: float, cap: int, clock, used=lambda: None, way: int = 0):
        """way: which of the port's counters this direction fills, 0 received, 1 sent."""
        self.clock, self.cap, self.used, self.way = clock, cap, used, way
        self.start = clock()
        self.from_, self.until = self.start + warm, self.start + seconds
        self.total = self.counted = 0
        self.ended: float | None = None
        self.mark = None                        # (the port's counter, our total) when the warm-up was over

    def add(self, size: int) -> None:
        now = self.clock()
        if now >= self.from_ and self.ended is None:          # what comes after the end is not of this window
            if self.mark is None and (port := self.used()):
                self.mark = (port[self.way], self.total)
            self.counted += size
        self.total += size
        if self.ended is None and (now >= self.until or self.total >= self.cap):
            self.ended = now

    @property
    def over(self) -> bool:
        return self.ended is not None or self.clock() >= self.until

    def _end(self) -> float:
        return min(self.ended if self.ended is not None else self.clock(), self.until)

    def mbps(self) -> float:
        end = self._end()
        if self.counted and end > self.from_:
            return self.counted * 8 / (end - self.from_) / 1e6
        # A line so fast that the cap was reached inside the warm-up: the whole of the phase is all there is.
        ran = end - self.start
        return self.total * 8 / ran / 1e6 if self.total and ran > 0 and self.ended is not None else 0.0

    def live(self) -> float:
        """For the gauge: in the warm-up what has come so far, which the result leaves out."""
        ran = self.clock() - self.start
        return self.mbps() or (self.total * 8 / ran / 1e6 if ran > 0 else 0.0)

    def others(self) -> float | None:
        """Mbit/s that crossed the port after the warm-up and were not ours. Ask at the end of the phase."""
        port, seconds = self.used(), self._end() - self.from_
        if not port or not self.mark or seconds <= 0:
            return None
        wire = port[self.way] - self.mark[0]
        return max(wire - (self.total - self.mark[1]) * HEADERS, 0) * 8 / seconds / 1e6


async def quiet(used, seconds: float, clock) -> tuple:
    """Mbit/s (received, sent) that cross the port while the test sends nothing."""
    before, began = used(), clock()
    if not before or seconds <= 0:
        return None, None
    await asyncio.sleep(seconds)
    after, ran = used(), clock() - began
    return tuple(max(now - then, 0) * 8 / ran / 1e6 for now, then in zip(after, before)) if after else (None, None)


def most(*found) -> float | None:
    known = [value for value in found if value is not None]
    return round(max(known), 1) if known else None
