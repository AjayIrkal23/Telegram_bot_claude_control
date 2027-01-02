"""Mouse, keys, letters and clipboard of an X server, through its test extension. A letter that the keyboard lacks is
put on a key that nobody uses (spare.py)."""
import ctypes as c
import time

from .clipboard import Clipboard
from .keymap import MODIFIERS
from .line import Line
from .loop import later
from .spare import Spare
from .xlib import CAPS_LOCK, TEST, KeyState, X, calm, pointer

BUTTONS = {0: 1, 1: 2, 2: 3, 3: 8, 4: 9}        # left, middle, right, back, forward
WHEEL = {(0, False): 4, (0, True): 5, (1, False): 6, (1, True): 7}      # up, down, left, right
EVDEV = 8                                       # an X key code is the one of the kernel plus 8
SHIFT, CONTROL, V = 42, 29, 47
CORE = 0x100                                    # XkbUseCoreKbd
LEARN = 0.03                                    # seconds until every program knows the new meaning of a key
FORGET = 0.1                                    # until a key may get yet another one: programs look it up late
LONG = 60                                       # letters without a key: the clipboard is quicker
BUSY = 1                                        # so long a text stays in the clipboard before another one replaces it


def keysym(letter: str) -> int:
    code = ord(letter)
    return code if 0x20 <= code <= 0x7E or 0xA0 <= code <= 0xFF else 0x01000000 + code


def _chunks(text: str, missing: set, room: int):
    """Parts of the text with at most `room` different letters that the layout lacks."""
    chunk = ""
    for letter in text:
        if letter in missing and len(set(chunk + letter) & missing) > room:
            yield chunk
            chunk = ""
        chunk += letter
    yield chunk


class Hands:
    holds_keys = False                         # the X server would repeat a held letter while the line is silent

    def __init__(self, display, keeper, hurry, put):
        """put(): something goes in now (stamp.py); hurry(): it is in, so the picture will change."""
        self._display, self._keeper, self._hurry, self._put = display, keeper, hurry, put
        self._place: dict | None = None
        self.known = None                       # where the pointer stands as far as the app knows
        self._line = Line(later)
        self._board = Clipboard(calm)
        self._spare = Spare(display, keeper)
        self._last = False                      # it is over: what waits goes in now
        self._pasted = 0.0                      # when the last Ctrl+V of ours went in

    def place(self, place: dict | None) -> None:
        self._place = place

    def flush(self) -> None:
        self._last = True
        self._line.flush()
        self._last = False
        X.XSync(self._display, 0)

    def end(self) -> None:
        self.flush()
        if self._spare.lent:
            time.sleep(FORGET)                  # the last letters may just have been typed
        self._spare.end()
        self._board.keep()

    # ---- what the gate calls

    @property
    def placed(self) -> bool:
        return self._place is not None

    def move(self, x: float, y: float) -> None:
        if self._place:
            to = (self._place["x"] + round(x * (self._place["w"] - 1)),
                  self._place["y"] + round(y * (self._place["h"] - 1)))
            self._line.do(lambda: setattr(self, "known", to))
            self._do(TEST.XTestFakeMotionEvent, -1, *to, 0)

    def button(self, number: int, down: bool) -> None:
        self._held("b", BUTTONS[number], down, TEST.XTestFakeButtonEvent)

    def wheel(self, axis: int, notches: int) -> None:
        for _ in range(abs(notches)):
            for down in (1, 0):
                self._do(TEST.XTestFakeButtonEvent, WHEEL[axis, notches > 0], down, 0)

    def key(self, code: int, down: bool) -> None:
        if code in MODIFIERS:
            self._held("k", code + EVDEV, down, TEST.XTestFakeKeyEvent)
        else:
            self._do(TEST.XTestFakeKeyEvent, code + EVDEV, down, 0)

    def type(self, text: str) -> None:
        self._line.do(lambda: self._type(text))         # in its turn: what it finds out has to hold until it is typed

    def _type(self, text: str) -> None:
        places = {letter: self._find(keysym(letter)) for letter in set(text)}
        missing = {letter for letter, place in places.items() if place is None}
        room = self._spare.look() if missing else 0
        if missing and (not room or len(text) > LONG):
            self._let_fetch()
            self._line.do(lambda: self._board.set(text) and (self._chord(CONTROL, V), self.pasted()))
            return
        lent = self._spare.lent
        for chunk in _chunks(text, missing, room):
            fresh = {letter for letter in chunk if letter in missing and keysym(letter) not in lent}
            if len(fresh) > len(self._spare.free):
                self._wait(FORGET)
            for letter in fresh:
                self._lend(keysym(letter), {keysym(one) for one in chunk})
            if fresh:
                self._wait(LEARN)
            for letter in chunk:
                if letter in missing:
                    lent.move_to_end(keysym(letter))
                    self._tap(lent[keysym(letter)], False)
                else:
                    self._tap(*places[letter])

    def clip_set(self, text: str) -> None:
        self._line.do(self._let_fetch)
        self._line.do(lambda: self._board.set(text))

    def _let_fetch(self) -> None:
        """GTK does not say when a program has fetched the text before this one, and a busy program does so late."""
        left = self._pasted + BUSY - time.monotonic()
        if left > 0 and not self._last:
            self._wait(left)

    def clip_get(self, done) -> None:
        self._line.do(lambda: self._board.get(done))

    def pasted(self) -> None:
        self._line.do(lambda: setattr(self, "_pasted", time.monotonic()))
        self._wait(FORGET)

    # ---- one after the other

    def _wait(self, seconds: float) -> None:
        if self._last:
            time.sleep(seconds)                 # no main loop runs any more; main.LAST bounds it all
        else:
            self._line.wait(seconds)

    def _do(self, function, *args) -> None:
        def call():
            self._put()                         # before: a second viewer may hear of it at once
            function(self._display, *args)
            X.XFlush(self._display)
            self._hurry()
        self._line.do(call)

    def _held(self, kind: str, code: int, down: bool, function) -> None:
        if down:
            self._line.do(lambda: self._keeper.held(kind, code, True))
        self._do(function, code, down, 0)
        if not down:
            self._line.do(lambda: (X.XSync(self._display, 0), self._keeper.held(kind, code, False)))

    def _chord(self, *codes: int) -> None:
        for code, down in [(one, True) for one in codes] + [(one, False) for one in reversed(codes)]:
            self.key(code, down)

    def _tap(self, code: int, shift: bool) -> None:
        if shift:
            self.key(SHIFT, True)
        for down in (1, 0):
            self._do(TEST.XTestFakeKeyEvent, code, down, 0)
        if shift:
            self.key(SHIFT, False)

    # ---- letters

    def _find(self, symbol: int):
        """(key, with Shift) for a letter that the present layout has."""
        state = KeyState()
        X.XkbGetState(self._display, CORE, c.byref(state))
        code = X.XKeysymToKeycode(self._display, symbol)
        if not code or self._spare.borrowed(code):
            return None
        for level in (0, 1):
            if X.XkbKeycodeToKeysym(self._display, code, state.group, level) == symbol:
                letter = chr(symbol) if symbol < 0x100 else ""
                turned = state.locked_mods & CAPS_LOCK and letter.lower() != letter.upper()
                return code, bool(level) != bool(turned)
        return None

    def _lend(self, symbol: int, needed: set) -> None:
        code = self._spare.lend(symbol, needed)
        self._line.do(lambda: self._spare.learn(code, symbol))

    def moved(self) -> tuple[int, int] | None:
        """Where the pointer is, when somebody else has moved it."""
        now = pointer(self._display)
        if now == self.known:
            return None
        self.known = now
        return now
