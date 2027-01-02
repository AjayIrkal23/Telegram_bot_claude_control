"""Mouse, keys, letters and clipboard of GNOME on Wayland, through the session that also shows the picture."""
import os
import threading
import time

import gi

gi.require_version("Gio", "2.0")
from gi.repository import Gio, GLib  # noqa: E402

from . import layout  # noqa: E402
from .line import Line  # noqa: E402
from .loop import later, soon  # noqa: E402
from .pipes import read_all, write_all  # noqa: E402

REMOTE = "org.gnome.Mutter.RemoteDesktop"
BUTTONS = {0: 0x110, 1: 0x112, 2: 0x111, 3: 0x113, 4: 0x114}        # left, middle, right, back, forward
CONTROL, V, SUPER, SHIFT, ESCAPE, NO_KEY = 29, 47, 125, 42, 1, 240
WAKE = 0.1                                      # seconds until the new mouse and keyboard are there
PASTED = 0.12                                   # until a program at rest has fetched what Ctrl+V gives it
BUSY = 2                                        # so long a busy one is waited for
STEP = 0.02                                     # between two looks whether it has
TEXTS = ["text/plain;charset=utf-8", "text/plain", "UTF8_STRING", "STRING"]
LONGEST = 1_000_000                             # bytes read from the clipboard
SLOW = 3                                        # seconds that a program may be silent while its clipboard goes over


class Hands:
    holds_keys = True                           # programs repeat a held key themselves, and stop when it goes up

    def __init__(self, bus, shortcut: bool, captured: bool | None, freed, put):
        """shortcut: whether this Mutter has Super+Shift+Escape, which takes the pointer back from Deskflow; captured:
        whether Deskflow has it now (capture.py; None when nobody knows); freed(): we have taken it back; put():
        something goes in now (stamp.py)."""
        self._bus, self._shortcut, self.captured, self._freed, self._put = bus, shortcut, captured, freed, put
        self._remote = self._stream = self._size = None
        self._line = Line(later)
        self._woken = False
        self._down: dict = {}                   # what is held, in the order in which it went down
        self._letters: dict = {}
        self._clip: str | None = None           # what we have put into the clipboard
        # Of that text: Mutter has made its own copy, so whoever asks now is a program; and one has it.
        self._copied, self._taken = threading.Event(), threading.Event()
        self._patience = BUSY
        self._clip_open, self._signal = False, 0

    def session(self, remote, stream, size) -> None:
        """Another session (None at its end), or another size of the picture."""
        if remote != self._remote:
            if self._signal:
                self._bus.signal_unsubscribe(self._signal)
            self._line.clear()
            self._down.clear()
            self._woken, self._clip_open, self._signal, self._clip = False, False, 0, None
        self._remote, self._stream, self._size = remote, stream, size

    def flush(self) -> None:
        self._line.flush()
        if self._bus and self._remote:
            self._bus.flush_sync(None)

    # ---- what the gate calls

    @property
    def placed(self) -> bool:
        return bool(self._size and self._size[0])

    def move(self, x: float, y: float) -> None:
        if self.placed:
            self._do("NotifyPointerMotionAbsolute", "(sdd)", self._stream, x * (self._size[0] - 1),
                     y * (self._size[1] - 1))

    def button(self, number: int, down: bool) -> None:
        self._do("NotifyPointerButton", "(ib)", BUTTONS[number], down)
        self._holds(("button", number), down)

    def wheel(self, axis: int, notches: int) -> None:
        self._do("NotifyPointerAxisDiscrete", "(ui)", axis, notches)

    def key(self, code: int, down: bool) -> None:
        self._do("NotifyKeyboardKeycode", "(ub)", code, down)
        self._holds(code, down)

    def _holds(self, what, down: bool) -> None:
        self._down.pop(what, None)
        if down:
            self._down[what] = True

    def type(self, text: str) -> None:
        if not self._ready():
            return
        self._letters = layout.letters(*layout.source())            # he may have switched it a moment ago
        if all(letter in self._letters for letter in text):
            for letter in text:
                for down in (True, False):
                    self._do("NotifyKeyboardKeysym", "(ub)", self._letters[letter], down)
            return
        self.clip_set(text)
        self._press(CONTROL, V)
        self.pasted()

    def pasted(self) -> None:
        self._line.wait(PASTED)
        self._line.do(lambda: self._until_taken(time.monotonic() + self._patience))

    def _until_taken(self, end: float, late: bool = False) -> None:
        """Where Ctrl+V means something else, as in a terminal, nobody ever takes the text. That holds him up once."""
        if self._taken.is_set():
            self._patience = BUSY
            if late:
                self._line.wait(PASTED)         # it still has to put the text in its place
        elif time.monotonic() >= end:
            self._patience = 0
        else:
            self._line.wait(STEP)
            self._line.do(lambda: self._until_taken(end, True))

    def clip_set(self, text: str) -> None:
        if self._ready():
            self._open_clip()

            def put():
                self._clip, self._copied, self._taken = text, threading.Event(), threading.Event()
                copied = self._copied
                self._send("SetSelection", "(a{sv})", {"mime-types": GLib.Variant("as", TEXTS)},
                           answered=lambda *_: copied.set())        # it asks for its copy before it answers
            self._line.do(put)

    def clip_get(self, done) -> None:
        """done(text) on the main loop."""
        if not self._ready():
            return
        self._open_clip()

        def read():
            soon(done, self._read())
        self._line.do(threading.Thread(target=read, daemon=True).start)

    # ---- before the first input

    def _ready(self) -> bool:
        """New devices lose what comes in their first moments: a movement of nothing and a key that does not exist
        call them. And while Deskflow has the pointer on another PC, every key, also of a password, would arrive there:
        then Mutter's own shortcut takes it back. Only then, because otherwise the program in front gets the Escape."""
        if self._remote is None:
            return False
        if not self._woken:
            self._woken = True
            self._send("NotifyPointerMotionRelative", "(dd)", 0.0, 0.0)
            self._press(NO_KEY)
            self._line.wait(WAKE)
        if self.captured is not False and self._shortcut:
            self.captured = False
            held = [one for one in self._down if isinstance(one, int)]      # a held Ctrl would make another shortcut
            self._strike([(one, False) for one in reversed(held)])
            self._press(SUPER, SHIFT, ESCAPE)
            self._strike([(one, True) for one in held])                     # so that their release arrives here
            self._freed()
        return True

    def _press(self, *codes: int) -> None:
        """All down one after the other, and up in the other order."""
        self._strike([(one, True) for one in codes] + [(one, False) for one in reversed(codes)])

    def _strike(self, keys: list[tuple]) -> None:
        for code, down in keys:
            self._line.do(lambda code=code, down=down: self._send("NotifyKeyboardKeycode", "(ub)", code, down))

    def _do(self, *call) -> None:
        if self._ready():
            self._line.do(lambda: self._send(*call))

    def _send(self, method: str, signature: str, *values, answered=None) -> None:
        """Nobody waits for the answer: the bus keeps the order, and an answer would only cost time."""
        if self._remote is not None:
            if method.startswith("Notify"):
                self._put()
            self._bus.call(REMOTE, self._remote, f"{REMOTE}.Session", method, GLib.Variant(signature, values), None,
                           Gio.DBusCallFlags.NO_AUTO_START, -1, None, answered)

    # ---- clipboard

    def _open_clip(self) -> None:
        if not self._clip_open:
            self._clip_open = True
            self._signal = self._bus.signal_subscribe(REMOTE, f"{REMOTE}.Session", "SelectionTransfer", self._remote,
                                                      None, 0, lambda *got: self._give(*got[5].unpack()))
            self._line.do(lambda: self._send("EnableClipboard", "(a{sv})", {}))

    def _file(self, method: str, args: GLib.Variant) -> int:
        reply, files = self._bus.call_with_unix_fd_list_sync(
            REMOTE, self._remote, f"{REMOTE}.Session", method, args, None, Gio.DBusCallFlags.NO_AUTO_START,
            SLOW * 1000, None, None)
        return files.get(reply.unpack()[0])

    def _give(self, _mime: str, serial: int) -> None:
        """A program asks for the text that we have put there. In a thread, because it may read slowly."""
        text, a_program, taken = (self._clip or "").encode(), self._copied.is_set(), self._taken

        def write():
            fine = False
            try:
                file = self._file("SelectionWrite", GLib.Variant("(u)", (serial,)))
                try:
                    fine = write_all(file, text, SLOW)
                finally:
                    os.close(file)
            except (GLib.Error, OSError):       # the program has stopped reading
                pass
            self._send("SelectionWriteDone", "(ub)", serial, fine)
            if a_program:
                taken.set()
        threading.Thread(target=write, daemon=True).start()

    def _read(self) -> str:
        """The text in the clipboard of the PC. In a thread. Right after a copy there it changes hands: for a moment
        nobody has it, or the one before sends nothing."""
        for wait in (0, 0.05, 0.2):
            time.sleep(wait)
            if (found := self._read_now()) is not None:
                return found
        return ""

    def _read_now(self) -> str | None:
        """None: nothing now. Mutter does not hand us back what we have put there ourselves."""
        for mime in TEXTS:
            try:
                file = self._file("SelectionRead", GLib.Variant("(s)", (mime,)))
            except GLib.Error as error:
                if "own selection" in error.message:
                    return self._clip or ""
                if "No selection owner" in error.message:
                    break                       # the next kind of text may be there, with \u0c95 for each letter
                continue
            try:
                found = read_all(file, LONGEST, SLOW)
            finally:
                os.close(file)
            return None if found == b"" else (found or b"").decode("utf-8", "replace")
        return None
