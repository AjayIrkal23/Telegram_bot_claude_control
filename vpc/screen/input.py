"""The only way from the app to mouse and keyboard, the same for the socket and for the direct path (contracts 14.2,
14.4). It knows who may control, what is held down, and lets go of it when the viewer falls silent.

`desk` is what the PC offers (mutter.py, x11.py):
    holds_keys                  False: the PC itself would repeat a held letter, so letters are only tapped
    placed                      False: there is no picture yet, so no movement goes in either
    move(x, y), button(number, down), wheel(axis, notches), key(evdev, down)
    type(text)                  letters, no control characters
    clip_set(text), clip_get(done)
    pasted()                    after Ctrl+V: what comes next waits until the program has fetched the text"""
import math

from .keymap import ALT, CONTROL, EVDEV, FUNCTION, MODIFIERS, REFUSED

SILENCE = 2.0                                   # seconds without a word while something is held
PIXELS, LINES, PAGE = 100, 3, 3                 # one notch of the wheel; a page is three of them
NOTCHES = 30                                    # of one message
LONGEST = 200_000                               # characters of a paste
RECENT = 60                                     # seconds: somebody at the desk who was quiet for longer has left
KINDS = frozenset(("mv", "btn", "wheel", "key", "tap", "text", "paste", "copy"))


def clean(text) -> str:
    """No control characters but new line and tab (security.md 4, rule 8)."""
    if not isinstance(text, str):
        return ""
    text = text[:LONGEST].replace("\r\n", "\n").replace("\r", "\n")
    return "".join(one for one in text if one in "\n\t" or not (ord(one) < 32 or 0x7F <= ord(one) < 0xA0
                                                               or 0xD800 <= ord(one) < 0xE000))


def _number(value) -> float | None:
    fine = isinstance(value, (int, float)) and not isinstance(value, bool) and math.isfinite(value)
    return float(value) if fine else None


class Gate:
    def __init__(self, desk, say, clock, view_only: bool = False, hold: bool = False):
        self._desk, self._say, self._clock = desk, say, clock
        self._looking, self._hold = view_only, hold
        self._local: float | None = None        # when somebody at the desk was seen last
        self._local_holds = False
        self._told: tuple | None = None
        self._heard = clock()
        self.keys: list[int] = []               # held, in the order in which they went down
        self.buttons: list[int] = []
        self._at: tuple | None = None           # where he has put the pointer
        self._rest = {0: 0.0, 1: 0.0}           # parts of a notch, for each axis

    # ---- who may

    @property
    def reason(self) -> str | None:
        if self._hold:
            return "face_guard"
        if self._looking:
            return "view_only"
        return "local_user" if self._local_holds else None

    def tell(self, again: bool = False) -> None:
        """Says who controls, when that has changed. What is held never outlives the right to hold it."""
        now = self.reason
        if now:
            self.release()
        if again or self._told != (now,):
            self._told = (now,)
            self._say({"t": "control", "granted": now is None, "reason": now})

    def hold(self, on: bool) -> None:
        self._hold = on
        self.tell()

    def take(self) -> None:
        """[Take control], and [Take over] when somebody sits there. The first tap only shows that somebody does."""
        was_looking, self._looking = self._looking, False
        there = self._local is not None and self._clock() - self._local < RECENT
        self._local_holds = was_looking and there
        self.tell()

    def give(self) -> None:
        self._looking = True
        self.tell()

    def local(self, ago: float = 0.0) -> None:
        """Somebody at the desk has moved or typed, `ago` seconds ago. Whoever took over stays in control until the desk
        was quiet for a while; the next one who sits down holds the input again."""
        if ago >= RECENT:
            return
        now = self._clock() - ago
        came = self._local is None or now - self._local >= RECENT
        self._local = now
        if came and not self._looking:
            self._local_holds = True
            self.tell()

    # ---- what

    def alive(self) -> None:
        self._heard = self._clock()

    def silent(self) -> None:
        """Called every now and then: a viewer who holds something says `ping`."""
        if (self.keys or self.buttons) and self._clock() - self._heard >= SILENCE:
            self.release()

    def release(self) -> None:
        self._rest = {0: 0.0, 1: 0.0}
        for number in reversed(self.buttons):
            self._desk.button(number, False)
        for code in reversed(self.keys):
            self._desk.key(code, False)
        self.keys, self.buttons = [], []

    def take_in(self, message: dict) -> None:
        kind = message.get("t")
        if kind in KINDS and self.reason is None:
            getattr(self, f"_{kind}")(message)

    def _mv(self, message: dict) -> None:
        x, y = _number(message.get("x")), _number(message.get("y"))
        if x is not None and y is not None:
            self._at = min(1.0, max(0.0, x)), min(1.0, max(0.0, y))
            self._desk.move(*self._at)

    def _there(self) -> None:
        """Once more to the same place, before something happens there: the hot corner of GNOME holds a pointer that
        comes out of it on one side, and somebody at the desk may have moved it."""
        if self._at and not self.buttons:
            self._desk.move(*self._at)

    def _btn(self, message: dict) -> None:
        number, down = message.get("b"), message.get("down")
        if type(number) is not int or not 0 <= number <= 4 or (number in self.buttons) == bool(down):
            return
        if down:
            if not self._desk.placed:           # it would press what lies under the pointer from before
                return
            self._there()
        (self.buttons.append if down else self.buttons.remove)(number)
        self._desk.button(number, bool(down))

    def _wheel(self, message: dict) -> None:
        unit = {"px": 1 / PIXELS, "line": 1 / LINES, "page": PAGE}.get(message.get("unit"))
        for axis, name in ((0, "dy"), (1, "dx")):
            delta = _number(message.get(name))
            if not unit or not delta or not self._desk.placed:
                continue
            rest = self._rest[axis] if self._rest[axis] * delta > 0 else 0.0        # the other way starts afresh
            total = min(NOTCHES, max(-NOTCHES, rest + delta * unit))
            notches = int(total + math.copysign(1e-9, total))
            self._rest[axis] = total - notches
            if notches:
                self._there()
                self._desk.wheel(axis, notches)

    def _key(self, message: dict) -> None:
        code, down = EVDEV.get(str(message.get("code"))), bool(message.get("down"))
        if code is None or (down and self._refused(code, self.keys)):
            return
        if down and code in self.keys:          # the PC repeats a held key by itself
            return
        if down and not self._desk.holds_keys and code not in MODIFIERS:
            self._press(code)
        elif down:
            self.keys.append(code)
            self._desk.key(code, True)
        elif code in self.keys:
            self.keys.remove(code)
            self._desk.key(code, False)

    def _tap(self, message: dict) -> None:
        mods = message.get("mods") or []
        code = EVDEV.get(str(message.get("code")))
        with_it = [EVDEV.get(str(one)) for one in mods] if isinstance(mods, list) else [None]
        if code is None or not set(with_it) <= MODIFIERS or self._refused(code, self.keys + with_it):
            return
        self._press(code, [one for one in dict.fromkeys(with_it) if one not in self.keys])

    def _press(self, code: int, mods=()) -> None:
        for one in mods:
            self._desk.key(one, True)
        if code in self.keys:                   # it is down already: up first, or nothing would happen
            self.keys.remove(code)
            self._desk.key(code, False)
        self._desk.key(code, True)
        self._desk.key(code, False)
        for one in reversed(mods):
            self._desk.key(one, False)

    @staticmethod
    def _refused(code: int, with_it) -> bool:
        """Ctrl+Alt+F1 to F12 would switch the PC to a text console, where nothing can be seen or typed from afar."""
        return code in REFUSED or code in FUNCTION and bool(CONTROL & set(with_it)) and bool(ALT & set(with_it))

    def _text(self, message: dict) -> None:
        with _Lifted(self):
            for line in clean(message.get("s")).replace("\n", "\0\n\0").replace("\t", "\0\t\0").split("\0"):
                if line in ("\n", "\t"):
                    self._press(EVDEV["Enter" if line == "\n" else "Tab"])
                elif line:
                    self._desk.type(line)

    def _paste(self, message: dict) -> None:
        text = clean(message.get("s"))
        if text:
            self._desk.clip_set(text)
            with _Lifted(self):
                self._press(EVDEV["KeyV"], [EVDEV["ControlLeft"]])
                self._desk.pasted()             # else the next text is what this Ctrl+V gets

    def _copy(self, message: dict) -> None:
        """What lies in the clipboard. It presses no Ctrl+C: in a terminal that would end the program."""
        self._desk.clip_get(lambda text: self.reason or self._say({"t": "clip", "text": clean(text)}))


class _Lifted:
    """A held Ctrl or Shift would turn typed letters into something else."""

    def __init__(self, gate: Gate):
        self._gate, self._mods = gate, [code for code in gate.keys if code in MODIFIERS]

    def __enter__(self):
        for code in reversed(self._mods):
            self._gate._desk.key(code, False)

    def __exit__(self, *_):
        for code in self._mods:
            self._gate._desk.key(code, True)
