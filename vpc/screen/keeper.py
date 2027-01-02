"""Lets go of what is held when the child dies without a word, killed or by a fault in a driver. Wayland does that by
itself; an X server keeps a pressed Shift or mouse button for ever, and then nobody at the desk can type any more. It
also keeps the letters on spare keys, until no key is left for the next one.

A process of its own from before anything else is loaded. It reads what is held from a pipe and ends with it."""
import os
import signal


class Keeper:
    def __init__(self):
        read, self._write = os.pipe()
        self.pid = os.fork()
        if self.pid == 0:
            os.setsid()                         # the agent ends the group of the child, not this one
            os.close(self._write)
            for number in (signal.SIGTERM, signal.SIGINT, signal.SIGHUP):
                signal.signal(number, signal.SIG_IGN)
            try:
                for one in (0, 1):              # the agent waits for the end of the child's output
                    os.dup2(os.open(os.devnull, os.O_RDWR), one)
                _watch(read)
            finally:
                os._exit(0)
        os.close(read)
        os.set_inheritable(self._write, False)

    def held(self, kind: str, code: int, down: bool) -> None:
        """kind: k key, b button, as X11 counts them. Said before it goes down and after it is up."""
        self._say(f"{'+' if down else '-'}{kind}{code}")

    def lent(self, code: int, symbol: int) -> None:
        """This key gives a letter that the layout lacks (spare.py), or nothing any more (0)."""
        self._say(f"={code} {symbol}")

    def _say(self, line: str) -> None:
        try:
            os.write(self._write, f"{line}\n".encode())
        except OSError:
            pass

    def end(self) -> None:
        os.close(self._write)
        try:
            os.waitpid(self.pid, 0)
        except ChildProcessError:
            pass


def _watch(read: int) -> None:
    held: list[str] = []
    lent: dict[int, int] = {}                   # key -> its letter
    with os.fdopen(read) as lines:
        for line in lines:
            what = line[1:].strip()
            if line[0] == "=":
                code, symbol = map(int, what.split())
                lent[code] = symbol
            elif line[0] == "+" and what not in held:
                held.append(what)
            elif line[0] == "-" and what in held:
                held.remove(what)
    if held or any(lent.values()):
        from .xlib import TEST, X, connect, learn, symbols
        display = connect()
        for what in reversed(held):
            up = TEST.XTestFakeButtonEvent if what[0] == "b" else TEST.XTestFakeKeyEvent
            up(display, int(what[1:]), 0, 0)
        now = symbols(display)
        for code, symbol in lent.items():
            if symbol and now[code][0] == symbol:       # else another layout has it
                learn(display, code, 0)
        X.XSync(display, 0)
        X.XCloseDisplay(display)
