"""Letters: what the keyboard layout of the PC can type, and calls that keep their order although some have to wait."""
import json
import os
import subprocess
from pathlib import Path

from test_screen_world import PYTHON, needs

from vpc.screen.line import Line

ROOT = Path(__file__).resolve().parents[2]


@needs(PYTHON)
def test_what_a_layout_can_type():
    """Mutter drops every other letter without a word, so exactly these may go as keys (the rest over the clipboard)."""
    code = ("import json; from vpc.screen.layout import letters; print(json.dumps({one: letters('xkb', one) for one in "
            "('us', 'us+intl', 'de', 'ru', 'in+kan', 'nonsense')} | {'ibus': letters('ibus', 'm17n:kn:itrans')}))")
    out = subprocess.run([PYTHON, "-c", code], cwd=ROOT, capture_output=True, text=True, timeout=20,
                         env=os.environ | {"PYTHONDONTWRITEBYTECODE": "1"}).stdout
    found = json.loads(out)
    ascii_letters = {chr(one) for one in range(0x20, 0x7F)}
    assert set(found["us"]) == ascii_letters <= set(found["us+intl"])
    assert found["de"]["ß"] == 0xDF and found["de"]["@"] == 0x40 and found["de"]["€"] == 0x20AC
    assert "a" not in found["ru"] and "ж" in found["ru"] and "ಕ" in found["in+kan"] and "é" not in found["us"]
    assert not [letter for table in found.values() for letter in table if ord(letter) < 0x20]
    assert found["nonsense"] == found["ibus"] == {}


class Clock:
    def __init__(self):
        self.waiting, self.did = [], []
        self.line = Line(lambda seconds, call: self.waiting.append((seconds, call)))

    def do(self, *names):
        for name in names:
            self.line.do(lambda name=name: self.did.append(name))

    def ring(self):
        seconds, call = self.waiting.pop(0)
        call()
        return seconds


def test_calls_keep_their_order():
    clock = Clock()
    clock.do("a")
    clock.line.wait(0.1)
    clock.do("b", "c")
    clock.line.wait(0.2)
    clock.do("d")
    assert clock.did == ["a"]
    assert clock.ring() == 0.1 and clock.did == ["a", "b", "c"]
    clock.do("e")
    assert clock.ring() == 0.2 and clock.did == list("abcde")
    clock.do("f")
    assert clock.did[-1] == "f" and not clock.waiting


def test_at_the_end_nothing_waits_and_after_it_nothing_comes():
    """The release of a key may be among what waits."""
    clock = Clock()
    clock.line.wait(0.1)
    clock.do("up")
    clock.line.wait(0.1)
    clock.do("gone")
    clock.line.flush()
    assert clock.did == ["up", "gone"]
    clock.ring()
    assert clock.did == ["up", "gone"] and not clock.waiting
    clock.line.wait(0.1)
    clock.do("of the old session")
    clock.line.clear()
    clock.ring()
    clock.do("new")
    assert clock.did == ["up", "gone", "new"]
