"""An upload that comes again after it is over (contracts 15, 22.6). A line can break in the very moment in which the file
gets its name: who did not hear "saved" asks once more, and must not be told that the name is taken, by its own file. And
what one device has stopped must not begin anew because the page on another one only sees a line that broke."""

from ..common.protocol import VpcError
from .transferbook import UPLOAD
from .transferup import LATER, asked

MOST = 4096  # saved files that are remembered


class Again:
    def __init__(self, clock):
        self.clock = clock
        self._saved: dict[str, tuple] = {}  # key of the address -> (device, until, size, sum, answer)
        self._stopped: dict[tuple, float] = {}  # (device that was sending, id of the row) -> until

    def saved(self, key: str, device: str | None, size: int, sum: str, answer: dict) -> None:
        while len(self._saved) >= MOST:
            del self._saved[next(iter(self._saved))]
        self._saved[key] = (device, self.clock.mono() + UPLOAD, size, sum, answer)

    def answer(self, request, key: str) -> dict | None:
        """The same as at the first time, but only to whoever knows the sum of what was saved. None: it is over."""
        if key not in self._saved:
            return None
        _, until, size, sum, answer = self._saved[key]
        try:
            _, want = asked(request)
        except VpcError:
            return None
        if until < self.clock.mono() or want not in (LATER, sum):
            return None
        return {"offset": size} if want == LATER else answer

    def end(self, device: str | None) -> None:
        self._saved = {key: one for key, one in self._saved.items() if device and one[0] != device}

    def stop(self, device: str | None, id: str) -> None:
        now = self.clock.mono()
        self._stopped = {key: until for key, until in self._stopped.items() if until > now}
        self._stopped[device, id] = now + UPLOAD

    def look(self, device: str | None, id: str) -> None:
        """Says it once. Whoever asks after that wants it: he has seen it, and tapped "Try again"."""
        if self._stopped.pop((device, id), 0) > self.clock.mono():
            raise VpcError("refused", "It was stopped on another device.", {"reason": "stopped"})
