"""The rules for mouse and keyboard, which hold for both paths (contracts 14.2, 14.4), against a desk that writes
down."""
import re
from pathlib import Path

import pytest

from vpc.screen import keymap
from vpc.screen.input import Gate, clean

CTRL, SHIFT, ALT, A, V, C = 29, 42, 56, 30, 47, 46


class Desk:
    def __init__(self, holds_keys=True):
        self.holds_keys, self.did, self.clip = holds_keys, [], "from the PC\x07"

    def __getattr__(self, name):
        return lambda *args: self.did.append((name, *args))

    def clip_get(self, done):
        done(self.clip)

    def take(self):
        did, self.did = self.did, []
        return did


class World:
    def __init__(self, holds_keys=True, **options):
        self.now, self.said = 1000.0, []
        self.desk = Desk(holds_keys)
        self.gate = Gate(self.desk, self.said.append, lambda: self.now, **options)
        self.gate.tell()

    def __call__(self, t, **fields):
        self.gate.alive()
        self.gate.take_in({"t": t, **fields})
        return self.desk.take()

    def control(self):
        told = [(one["granted"], one["reason"]) for one in self.said if one["t"] == "control"]
        self.said.clear()
        return told


def tap(*codes):
    """What the desk gets for keys that go down and up again, the last one inside the others."""
    return [("key", one, True) for one in codes] + [("key", one, False) for one in reversed(codes)]


def test_pointer_and_buttons():
    w = World()
    assert w("mv", x=0.25, y=1) == [("move", 0.25, 1.0)]
    assert w("mv", x=-3, y=9) == [("move", 0.0, 1.0)]
    for x in (None, "1", float("nan"), float("inf"), True, [1]):
        assert w("mv", x=x, y=0.5) == []
    assert w("btn", b=0, down=True) == [("move", 0.0, 1.0), ("button", 0, True)]        # surely at that place
    assert w("btn", b=2, down=True) == [("button", 2, True)]        # but nothing moves while something is held
    assert w("btn", b=2, down=False) == [("button", 2, False)]
    assert w("btn", b=0, down=True) == []
    assert w("btn", b=2, down=False) == []      # releasing what is not down is an error for Mutter
    assert w("btn", b=0, down=False) == [("button", 0, False)]
    for number in (-1, 5, 1.0, "0", None, True):
        assert w("btn", b=number, down=True) == []


def test_wheel_adds_up():
    w = World()
    assert [w("wheel", dx=0, dy=40, unit="px") for _ in range(3)] == [[], [], [("wheel", 0, 1)]]
    assert w("wheel", dx=0, dy=80, unit="px") == [("wheel", 0, 1)]              # 20 were left over
    assert w("wheel", dx=0, dy=-100, unit="px") == [("wheel", 0, -1)]
    assert w("wheel", dx=-3, dy=6, unit="line") == [("wheel", 0, 2), ("wheel", 1, -1)]
    assert [w("wheel", dx=0, dy=1, unit="line") for _ in range(3)] == [[], [], [("wheel", 0, 1)]]
    assert w("wheel", dx=0, dy=-1, unit="page") == [("wheel", 0, -3)]
    assert w("wheel", dx=0, dy=1e9, unit="px") == [("wheel", 0, 30)]
    w("mv", x=0.5, y=0.25)
    assert w("wheel", dx=0, dy=100, unit="px") == [("move", 0.5, 0.25), ("wheel", 0, 1)]
    for bad in ({"dy": 100}, {"dy": 100, "unit": "mile"}, {"dy": float("nan"), "unit": "px"}, {"unit": "px"}):
        assert w("wheel", **bad) == []


def test_a_key_is_held_on_wayland_and_tapped_on_x11():
    w = World()
    assert w("key", code="KeyA", down=True) == [("key", A, True)]
    assert w("key", code="KeyA", down=True) == []               # the browser repeats, and so does the PC
    assert w("key", code="KeyA", down=False) == [("key", A, False)]
    assert w("key", code="KeyA", down=False) == []
    w = World(holds_keys=False)
    assert w("key", code="KeyA", down=True) == tap(A)           # X would repeat it as long as the line is silent
    assert w("key", code="KeyA", down=True) == tap(A)
    assert w("key", code="KeyA", down=False) == []
    assert w("key", code="ShiftLeft", down=True) == [("key", SHIFT, True)]
    assert w("key", code="ShiftLeft", down=False) == [("key", SHIFT, False)]
    for code in ("Nothing", None, 5, ["KeyA"]):
        assert w("key", code=code, down=True) == []


def test_tap_with_modifiers():
    w = World()
    assert w("tap", code="KeyC", mods=["ControlLeft", "ShiftLeft"]) == [
        ("key", CTRL, True), ("key", SHIFT, True), ("key", C, True), ("key", C, False), ("key", SHIFT, False),
        ("key", CTRL, False)]
    w("key", code="ControlLeft", down=True)
    assert w("tap", code="KeyC", mods=["ControlLeft"]) == tap(C)                # Ctrl is down already and stays so
    assert w.gate.keys == [CTRL]
    for bad in ({"mods": ["KeyA"]}, {"mods": "ControlLeft"}, {"mods": [None]}):
        assert w("tap", code="KeyC", **bad) == []


def test_never_to_a_text_console_and_never_off():
    w = World()
    w("key", code="ControlLeft", down=True)
    w("key", code="AltRight", down=True)
    for number in range(1, 13):
        assert w("key", code=f"F{number}", down=True) == []
        assert w("tap", code=f"F{number}") == []
        assert w("tap", code=f"F{number}", mods=["AltLeft"]) == []
    w.gate.release()
    w.desk.take()
    assert w("tap", code="F3", mods=["ControlRight", "AltLeft"]) == []
    assert w("tap", code="F4", mods=["AltLeft"]) == [("key", ALT, True), *tap(62), ("key", ALT, False)]
    assert w("tap", code="Power") == w("key", code="Sleep", down=True) == []


def test_text():
    w = World()
    assert w("text", s="Hé\r\nb\tc\x1b\x07\x9b") == [("type", "Hé"), *tap(28), ("type", "b"), *tap(15), ("type", "c")]
    w("key", code="ShiftLeft", down=True)
    assert w("text", s="x") == [("key", SHIFT, False), ("type", "x"), ("key", SHIFT, True)]
    assert w.gate.keys == [SHIFT]
    assert w("text", s=5) == w("text") == [("key", SHIFT, False), ("key", SHIFT, True)]


def test_paste_and_copy():
    w = World()
    assert w("paste", s="a\x00b\nc") == [("clip_set", "ab\nc"), ("key", CTRL, True), *tap(V), ("key", CTRL, False)]
    w("key", code="ControlLeft", down=True)                     # he holds it: the browser saw his Ctrl+V
    assert w("paste", s="a") == [("clip_set", "a"), ("key", CTRL, False), ("key", CTRL, True), *tap(V),
                                 ("key", CTRL, False), ("key", CTRL, True)]
    assert w("paste", s="\x07") == []
    w.said.clear()
    assert w("copy") == [] and w.said == [{"t": "clip", "text": "from the PC"}]


def test_clean():
    assert clean("a\u202eb😀\ud800\x7f") == "a\u202eb😀"
    assert len(clean("x" * 10 ** 6)) == 200_000 and clean(None) == ""


def held(w):
    w("btn", b=0, down=True)
    w("key", code="ShiftLeft", down=True)
    w("key", code="KeyA", down=True)
    return [("button", 0, False), ("key", A, False), ("key", SHIFT, False)]


def test_a_silent_viewer_lets_go():
    w = World()
    ups = held(w)
    w.now += 1.9
    w.gate.silent()
    assert w.desk.take() == []
    w("ping")
    w.now += 1.9
    w.gate.silent()
    assert w.desk.take() == []
    w.now += 0.1
    w.gate.silent()
    assert w.desk.take() == ups
    w.now += 60
    w.gate.silent()
    w.gate.release()
    assert w.desk.take() == [] and w("key", code="KeyA", down=False) == []


@pytest.mark.parametrize("take_away,reason", [(lambda gate: gate.hold(True), "face_guard"), (Gate.give, "view_only"),
                                              (Gate.local, "local_user")])
def test_whoever_may_no_longer_holds_nothing(take_away, reason):
    w = World()
    ups = held(w)
    assert w.control() == [(True, None)]
    take_away(w.gate)
    assert w.desk.take() == ups and w.control() == [(False, reason)]
    for message in ({"t": "mv", "x": 0, "y": 0}, {"t": "btn", "b": 0, "down": True}, {"t": "text", "s": "a"},
                    {"t": "wheel", "dy": 500, "unit": "px"}, {"t": "key", "code": "KeyA", "down": True}, {"t": "copy"},
                    {"t": "tap", "code": "KeyA"}, {"t": "paste", "s": "a"}):
        assert w(**message) == [] and w.said == []


def test_face_guard_wins_and_is_lifted_only_from_inside():
    w = World(view_only=True, hold=True)
    assert w.control() == [(False, "face_guard")]
    w.gate.take()
    assert w.gate.reason == "face_guard" and w.control() == []
    w.gate.hold(False)
    assert w.control() == [(True, None)]


def test_somebody_at_the_desk():
    w = World(view_only=True)
    assert w.control() == [(False, "view_only")]
    w.gate.local()
    assert w.control() == []
    w.gate.take()                               # [Take control]: he learns that somebody sits there
    assert w.control() == [(False, "local_user")] and w("tap", code="KeyA") == []
    w.gate.take()                               # [Take over]
    assert w.control() == [(True, None)] and w("tap", code="KeyA") == tap(A)
    for _ in range(5):                          # they go on typing: he stays in control
        w.now += 30
        w.gate.local()
    assert w.control() == []
    w.now += 61
    w.gate.local()                              # the next one who sits down
    assert w.control() == [(False, "local_user")]
    w.now += 61
    w.gate.give()
    w.gate.take()                               # nobody is there any more
    assert w.control() == [(False, "view_only"), (True, None)]


def test_every_key_of_a_keyboard():
    """The numbers of the kernel, and a place for each key that a browser can name."""
    names = {**{f"Key{one}": one for one in "ABCDEFGHIJKLMNOPQRSTUVWXYZ"}, **{f"Digit{n}": n for n in range(10)},
             **{f"F{n}": n for n in range(1, 25)}, **{f"Numpad{n}": n for n in range(10)}}
    others = ("Escape Backquote Minus Equal Backspace Tab BracketLeft BracketRight Backslash CapsLock Semicolon Quote "
              "Enter ShiftLeft Comma Period Slash ShiftRight ControlLeft MetaLeft AltLeft Space AltRight MetaRight "
              "ContextMenu ControlRight PrintScreen ScrollLock Pause Insert Home PageUp Delete End PageDown ArrowUp "
              "ArrowLeft ArrowDown ArrowRight NumLock NumpadDivide NumpadMultiply NumpadSubtract NumpadAdd NumpadEnter "
              "NumpadDecimal IntlBackslash IntlRo IntlYen AudioVolumeMute AudioVolumeDown AudioVolumeUp MediaPlayPause "
              "MediaTrackNext MediaTrackPrevious MediaStop BrowserBack BrowserForward BrowserHome LaunchMail").split()
    assert not [name for name in [*names, *others] if name not in keymap.EVDEV]
    header = Path("/usr/include/linux/input-event-codes.h")
    if header.exists():
        kernel = dict(re.findall(r"#define KEY_(\w+)\s+(\d+)\b", header.read_text()))
        special = {f"Digit{n}": str(n) for n in range(10)} | {f"Numpad{n}": f"KP{n}" for n in range(10)}
        for name, short in names.items():
            assert keymap.EVDEV[name] == int(kernel[special.get(name, str(short) if name[0] != "F" else name)]), name
    assert max(keymap.EVDEV.values()) + 8 <= 255                # X11 knows no higher key


def test_every_key_that_the_app_names():
    """The app (P7) and its bars of buttons: whatever they name has to exist here."""
    area = Path(__file__).parents[1] / "web" / "src" / "areas" / "screen"
    code = re.compile(r"""['"]((?:Key[A-Z]|Digit\d|F\d{1,2}|Arrow\w+|Numpad\w+|"""
                      r"""(?:Control|Shift|Alt|Meta)(?:Left|Right)|Audio\w+|Media\w+|Escape|Tab|Enter|Backspace|Delete|Insert|PrintScreen|PageUp|PageDown))['"]""")
    for file in area.rglob("*.ts*") if area.exists() else ():
        for name in code.findall(file.read_text()):
            assert name in keymap.EVDEV or not re.match(r"Key|Digit|F\d", name), f"{file.name}: {name}"
