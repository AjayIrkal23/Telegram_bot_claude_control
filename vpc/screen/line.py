"""Calls that keep their order although some of them have to wait: a new keyboard needs a moment before its first key, a
program needs one to fetch the clipboard. The main loop goes on meanwhile."""
import traceback


def _tried(call) -> None:
    """One that fails must not take those behind it along: the release of a key may be among them."""
    try:
        call()
    except Exception:
        traceback.print_exc()


class Line:
    def __init__(self, later):
        self._later = later                     # later(seconds, call)
        self._waiting: list | None = None
        self._turn = 0

    def do(self, call) -> None:
        if self._waiting is None:
            call()
        else:
            self._waiting.append(call)

    def wait(self, seconds: float) -> None:
        """What comes after this waits so long."""
        if self._waiting is not None:
            self._waiting.append(seconds)
            return
        self._waiting = []
        turn = self._turn
        self._later(seconds, lambda: turn == self._turn and self._go_on())

    def _go_on(self) -> None:
        waiting, self._waiting = self._waiting, None
        for one in waiting:
            if callable(one):
                self.do(lambda one=one: _tried(one))
            else:
                self.wait(one)

    def flush(self) -> None:
        """At once: the release of a key may be among them, and there is no time left."""
        waiting = self.clear()
        for one in waiting:
            if callable(one):
                _tried(one)

    def clear(self) -> list:
        self._turn += 1
        waiting, self._waiting = self._waiting or [], None
        return waiting
