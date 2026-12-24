"""vpc-screen: the live picture of one monitor for one viewer (contracts 14.4). Started by the agent, never by hand:

    /usr/bin/python3 -I -B vpc/screen/main.py

Its first line of input is the config, every further one a message; its output is frames. It ends with its input."""
import faulthandler
import json
import os
import signal
import sys

LONGEST = 4 * 1024 * 1024                       # bytes of one line, as much as the app may send
STUCK = 15                                      # seconds: a driver or a sound server that never answers
LAST = 1.5                                      # seconds for letting go; the agent kills after 2


class Lines:
    """Lines of standard input, read without a buffer that would keep some of them back."""

    def __init__(self, fd: int):
        self._fd, self._rest = fd, b""

    def read(self) -> list[dict] | None:
        """The messages that are there, None at the end of the input."""
        try:
            data = os.read(self._fd, 262144)
        except BlockingIOError:
            return []
        except OSError:
            return None
        if not data or len(self._rest) > LONGEST:
            return None
        *lines, self._rest = (self._rest + data).split(b"\n")
        return [message for line in lines if (message := _parsed(line)) is not None]

    def first(self) -> dict | None:
        """The config; what came with it stays for later."""
        while b"\n" not in self._rest:
            data = os.read(self._fd, 65536)
            if not data:
                return None
            self._rest += data
        line, _, self._rest = self._rest.partition(b"\n")
        return _parsed(line)

    def rest(self) -> list[dict]:
        *lines, self._rest = self._rest.split(b"\n")
        return [message for line in lines if (message := _parsed(line)) is not None]


def _parsed(line: bytes) -> dict | None:
    try:
        found = json.loads(line)
    except (ValueError, RecursionError):
        return None
    return found if isinstance(found, dict) else None


def direct() -> bool:
    """Whether this PC has the parts of the direct path (the capability `rtc`)."""
    try:
        from vpc.screen import rtc
        rtc.Gst.init(None)
        return rtc.available()
    except (ImportError, ValueError):           # ValueError: gi has no such namespace
        return False


def main() -> None:
    if sys.argv[1:] == ["--rtc"]:
        print("yes" if direct() else "no")
        return
    lines = Lines(0)
    config = lines.first()
    if config is None or config.get("backend") not in ("mutter", "x11") or not isinstance(config.get("monitor"), str):
        sys.exit("vpc-screen: the first line is no config")
    from vpc.screen.frames import Out
    from vpc.screen.keeper import Keeper
    keeper = Keeper() if config["backend"] == "x11" else None       # before anything starts a thread
    os.environ.setdefault("CUDA_DEVICE_ORDER", "PCI_BUS_ID")
    os.environ.setdefault("NO_AT_BRIDGE", "1")
    out_fd = os.dup(1)
    os.dup2(2, 1)                               # a library that prints must not write between our frames

    from vpc.screen import session
    from vpc.screen.loop import GLib, every, readable, soon, tried
    loop = GLib.MainLoop()
    out = Out(out_fd, lambda: soon(loop.quit))
    session.prepare()
    faulthandler.dump_traceback_later(STUCK, exit=True)
    try:
        watch = session.Watch(config, out, keeper, loop.quit)
    except (ConnectionError, GLib.Error) as error:
        out.say({"t": "closed", "reason": "logout"})
        out.close(0.5)
        sys.exit(f"vpc-screen: {error}")

    def heard(messages) -> None:
        for message in messages:
            tried(watch.hear, message, True)

    def read() -> bool:
        found = lines.read()
        if found is None:
            loop.quit()
            return False
        heard(found)
        return True

    def begin() -> None:
        watch.start()
        heard(lines.rest())
        os.set_blocking(0, False)
        readable(0, read)
    GLib.unix_signal_add(GLib.PRIORITY_HIGH, signal.SIGTERM, loop.quit)
    every(3, lambda: faulthandler.dump_traceback_later(STUCK, exit=True))
    soon(begin)
    loop.run()
    signal.signal(signal.SIGALRM, signal.SIG_DFL)
    signal.setitimer(signal.ITIMER_REAL, LAST)  # whatever hangs now: the end of the process lets go of the rest
    watch.let_go()
    out.close(0.3)
    if keeper:
        keeper.end()
    os._exit(0)                                 # without waiting for the threads of GStreamer


if __name__ == "__main__":
    sys.path[:] = [os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))] + [
        one for one in sys.path if os.path.abspath(one) != os.path.dirname(os.path.abspath(__file__))]
    main()
