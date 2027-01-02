"""vpc-talk: one conversation with the room (SPEC talk 5.6). Started by the agent, never by hand:

    /usr/bin/python3 -I -B vpc/talk/main.py

Input and output are frames `[u32 BE length][u8 type][payload]` (contracts 14.4); the first input is the config. It ends
with its input. With `--parts` it only says whether this PC has what a conversation needs."""
import faulthandler
import json
import os
import signal
import struct
import sys
import traceback

HEAD = struct.Struct(">IB")
LONGEST = 1024 * 1024                           # bytes of one frame: an offer of the app is 100,000 at most
STUCK = 15                                      # seconds: a driver or a sound server that never answers
LAST = 1.5                                      # seconds for letting go; the agent kills after 2


class Frames:
    """Frames of standard input, read without a buffer that would keep some of them back."""

    def __init__(self, fd: int):
        self._fd, self._rest = fd, b""

    def read(self) -> list[tuple[int, bytes]] | None:
        """(type, payload) of those that are there, None at the end of the input."""
        try:
            data = os.read(self._fd, 262144)
        except BlockingIOError:
            return []
        except OSError:
            return None
        if not data:
            return None
        self._rest += data
        return self._taken()

    def first(self) -> list[tuple[int, bytes]] | None:
        """Waits for the config; what came with it follows it."""
        found = self._taken()
        while found == []:
            found = self.read()
        return found

    def _taken(self) -> list[tuple[int, bytes]] | None:
        found = []
        while len(self._rest) >= HEAD.size:
            size, kind = HEAD.unpack_from(self._rest)
            if size > LONGEST:
                return None
            if len(self._rest) < HEAD.size + size:
                break
            found.append((kind, self._rest[HEAD.size:HEAD.size + size]))
            self._rest = self._rest[HEAD.size + size:]
        return found


def _parsed(payload: bytes) -> dict | None:
    try:
        found = json.loads(payload)
    except (ValueError, RecursionError):
        return None
    return found if isinstance(found, dict) else None


def parts() -> bool:
    """Whether this PC has the parts of a conversation (the capability `talk`). It says nothing about devices."""
    try:
        from vpc.talk import chain
        return chain.available()
    except (ImportError, ValueError):           # ValueError: gi has no such namespace
        return False


def main() -> None:
    if sys.argv[1:] == ["--parts"]:
        print("yes" if parts() else "no")
        return
    frames_in = Frames(0)
    found = frames_in.first()
    config = _parsed(found[0][1]) if found and found[0][0] == 0 else None
    if config is None or not all(isinstance(config.get(name), str) and config[name]
                                 for name in ("name", "mic", "speaker")):
        sys.exit("vpc-talk: the first frame is no config")
    os.environ.setdefault("NO_AT_BRIDGE", "1")
    out_fd = os.dup(1)
    os.dup2(2, 1)                               # a library that prints must not write between our frames

    from vpc.screen.desktop import Desktop
    from vpc.screen.frames import AGENT, APP, AUDIO, Out
    from vpc.screen.loop import GLib, every, readable, soon, tried
    from vpc.talk.session import Session
    loop = GLib.MainLoop()
    out = Out(out_fd, lambda: soon(loop.quit))
    faulthandler.dump_traceback_later(STUCK, exit=True)
    session = Session(config, out, Desktop(), loop.quit)

    def take(frames) -> None:
        for kind, payload in frames:
            if kind == AUDIO:
                tried(session.voice, payload)
            elif kind in (APP, AGENT) and (message := _parsed(payload)) is not None:
                tried(session.app if kind == APP else session.agent, message)

    def read() -> bool:
        frames = frames_in.read()
        if frames is None:
            loop.quit()
            return False
        take(frames)
        return True

    def begin() -> None:
        try:
            session.start()
        except Exception:                       # else the app would wait for ever
            traceback.print_exc()
            session.close("failed")
        take(found[1:])
        os.set_blocking(0, False)
        readable(0, read)
    GLib.unix_signal_add(GLib.PRIORITY_HIGH, signal.SIGTERM, loop.quit)
    every(3, lambda: faulthandler.dump_traceback_later(STUCK, exit=True))
    soon(begin)
    loop.run()
    signal.signal(signal.SIGALRM, signal.SIG_DFL)
    signal.setitimer(signal.ITIMER_REAL, LAST)  # whatever hangs now: the end of the process ends the recording
    session.let_go()
    out.close(0.3)
    os._exit(0)                                 # without waiting for the threads of GStreamer


if __name__ == "__main__":
    sys.path[:] = [os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))] + [
        one for one in sys.path if os.path.abspath(one) != os.path.dirname(os.path.abspath(__file__))]
    main()
