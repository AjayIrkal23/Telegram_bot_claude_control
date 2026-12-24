"""Mouse, keys, letters and clipboard of an X server, through its test extension. A letter that the keyboard lacks is
put on a key that nobody uses, for as long as it takes."""
import collections
import ctypes as c

from .clipboard import Clipboard
from .keymap import MODIFIERS
from .line import Line
from .loop import later
from .xlib import CAPS_LOCK, TEST, UL, I, KeyState, X, calm, pointer

BUTTONS = {0: 1, 1: 2, 2: 3, 3: 8, 4: 9}        # left, middle, right, back, forward
WHEEL = {(0, False): 4, (0, True): 5, (1, False): 6, (1, True): 7}      # up, down, left, right
EVDEV = 8                                       # an X key code is the one of the kernel plus 8
SHIFT, CONTROL, V = 42, 29, 47
CORE = 0x100                                    # XkbUseCoreKbd
LEARN = 0.03                                    # seconds until every program knows the new meaning of a key
FORGET = 0.1                                    # until a key may get yet another one: programs look it up late
LONG = 60                                       # letters without a key: the clipboard is quicker


def keysym(letter: str) -> int:
    code = ord(letter)
    return code if 0x20 <= code <= 0x7E or 0xA0 <= code <= 0xFF else 0x01000000 + code


class Hands:
    holds_keys = False                          # the X server would repeat a held letter while the line is silent

    def __init__(self, display, keeper, hurry):
        """hurry(): something was put in, so the picture will change."""
        self._display, self._keeper, self._hurry = display, keeper, hurry
        self._place: dict | None = None
        self.known = None                       # where the pointer stands as far as the app knows
        self._line = Line(later)
        self._board = Clipboard(calm)
        self._lent: collections.OrderedDict = collections.OrderedDict()     # keysym -> spare key, longest unused first
        self._spare = self._unused()
        self._all = list(self._spare)

    def place(self, place: dict | None) -> None:
        self._place = place

    def flush(self) -> None:
        self._line.flush()
        X.XSync(self._display, 0)

    def end(self) -> None:
        self.flush()
        for code in self._lent.values():
            self._learn(code, 0)
        X.XSync(self._display, 0)
        self._lent.clear()
        self._spare = list(self._all)
        self._board.keep()

    # ---- what the gate calls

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
        places = {letter: self._find(keysym(letter)) for letter in set(text)}
        missing = {letter for letter, place in places.items() if place is None}
        if missing and (not self._all or len(text) > LONG):
            if self._board.set(text):
                self._chord(CONTROL, V)
                self._line.wait(FORGET)
            return
        for chunk in self._chunks(text, missing):
            fresh = {letter for letter in chunk if letter in missing and keysym(letter) not in self._lent}
            if len(fresh) > len(self._spare):
                self._line.wait(FORGET)
            for letter in fresh:
                self._lend(keysym(letter), {keysym(one) for one in chunk})
            if fresh:
                self._line.wait(LEARN)
            for letter in chunk:
                if letter in missing:
                    self._lent.move_to_end(keysym(letter))
                    self._tap(self._lent[keysym(letter)], False)
                else:
                    self._tap(*places[letter])

    def clip_set(self, text: str) -> None:
        self._line.do(lambda: self._board.set(text))

    def clip_get(self, done) -> None:
        self._line.do(lambda: self._board.get(done))

    # ---- one after the other

    def _do(self, function, *args) -> None:
        def call():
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
        if not code or code in self._all:
            return None
        for level in (0, 1):
            if X.XkbKeycodeToKeysym(self._display, code, state.group, level) == symbol:
                letter = chr(symbol) if symbol < 0x100 else ""
                turned = state.locked_mods & CAPS_LOCK and letter.lower() != letter.upper()
                return code, bool(level) != bool(turned)
        return None

    def _chunks(self, text: str, missing: set):
        """Parts of the text for whose letters the spare keys are enough."""
        chunk = ""
        for letter in text:
            if letter in missing and len(set(chunk + letter) & missing) > len(self._all):
                yield chunk
                chunk = ""
            chunk += letter
        yield chunk

    def _lend(self, symbol: int, needed: set) -> None:
        if self._spare:
            code = self._spare.pop(0)
        else:
            oldest = next(one for one in self._lent if one not in needed)
            code = self._lent.pop(oldest)
        self._lent[symbol] = code
        self._line.do(lambda: (self._learn(code, symbol), X.XSync(self._display, 0)))

    def _learn(self, code: int, symbol: int) -> None:
        X.XChangeKeyboardMapping(self._display, code, 2, (UL * 2)(symbol, symbol), 1)

    def _unused(self) -> list[int]:
        first, last, each = I(), I(), I()
        X.XDisplayKeycodes(self._display, c.byref(first), c.byref(last))
        count = last.value - first.value + 1
        table = X.XGetKeyboardMapping(self._display, first.value, count, c.byref(each))
        found = [first.value + key for key in range(count)
                 if not any(table[key * each.value + level] for level in range(each.value))]
        X.XFree(table)
        return found

    def moved(self) -> tuple[int, int] | None:
        """Where the pointer is, when somebody else has moved it."""
        now = pointer(self._display)
        if now == self.known:
            return None
        self.known = now
        return now
