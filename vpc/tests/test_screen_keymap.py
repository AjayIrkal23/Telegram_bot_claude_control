"""The keys that a browser names, as the numbers of the kernel (contracts 14.1, `KeyboardEvent.code`)."""
import re
from pathlib import Path

from vpc.screen import keymap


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
                      r"""(?:Control|Shift|Alt|Meta)(?:Left|Right)|Audio\w+|Media\w+|Escape|Tab|Enter|Backspace|"""
                      r"""Delete|Insert|PrintScreen|PageUp|PageDown))['"]""")
    for file in area.rglob("*.ts*") if area.exists() else ():
        for name in code.findall(file.read_text()):
            assert name in keymap.EVDEV or not re.match(r"Key|Digit|F\d", name), f"{file.name}: {name}"
