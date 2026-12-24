"""Letters: what the keyboard layout of the PC can type, calls that keep their order although some have to wait, and the
pipes of the clipboard."""
import json
import os
import subprocess
import threading
import time
from pathlib import Path

from test_screen_world import PYTHON, needs

from vpc.screen.line import Line
from vpc.screen.pipes import read_all, write_all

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


def pipe() -> tuple[int, int]:
    """As Mutter makes them: neither end waits."""
    ends = os.pipe()
    for one in ends:
        os.set_blocking(one, False)
    return ends


def test_a_program_that_writes_late_and_in_parts():
    read, write = pipe()

    def program():
        for part in (b"from ", b"afar"):
            time.sleep(0.05)
            os.write(write, part)
        os.close(write)
    threading.Thread(target=program, daemon=True).start()
    assert read_all(read, 1000, 2) == b"from afar"
    os.close(read)


def test_a_program_that_promises_text_and_sends_none():
    read, write = pipe()
    os.write(write, b"half")
    began = time.monotonic()
    assert read_all(read, 1000, 0.1) is None and time.monotonic() - began < 1
    assert not write_all(write, b"x" * 1_000_000, 0.1) and time.monotonic() - began < 1
    os.close(read)
    os.close(write)


def test_a_long_text_goes_through_whole_and_a_longer_one_is_cut():
    text = os.urandom(300_000)
    for longest in (1_000_000, 100_000):
        read, write = pipe()
        done = []

        def program(write=write, done=done):
            try:
                done.append(write_all(write, text, 2))
            except BrokenPipeError:             # nobody reads the rest
                done.append(False)
            os.close(write)
        writer = threading.Thread(target=program)
        writer.start()
        assert read_all(read, longest, 2) == text[:longest]
        os.close(read)
        writer.join(5)
        assert done == [longest > len(text)]
