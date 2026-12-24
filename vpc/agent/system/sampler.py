"""A figure that is the difference between two samples (CPU, rates). One last sample serves all who ask: an answer
younger than FRESH is given again, and when nobody asked for OLD seconds two samples are taken APART seconds apart, so
that the figures are those of now and never an average since long ago (contracts 18). `read` blocks: run it in a
thread."""
import threading
import time

FRESH, OLD, APART = 0.8, 5.0, 1.0


class Sampler:
    def __init__(self, take, figure, clock=time.monotonic, sleep=time.sleep):
        """take() -> a sample; figure(before, now, seconds) -> what is answered."""
        self.take, self.figure, self.clock, self.sleep = take, figure, clock, sleep
        self._lock = threading.Lock()
        self._last = None                       # (when, sample, answer)

    def read(self, fresh: float = FRESH):
        """fresh: how old the answer may be for this caller; below OLD."""
        with self._lock:
            now = self.clock()
            if self._last and now - self._last[0] < fresh:
                return self._last[2]
            if not self._last or now - self._last[0] > OLD:
                before_at, before = self.clock(), self.take()
                self.sleep(APART)
            else:
                before_at, before = self._last[0], self._last[1]
            sample, at = self.take(), self.clock()
            answer = self.figure(before, sample, max(at - before_at, 0.001))
            self._last = (at, sample, answer)
            return answer
