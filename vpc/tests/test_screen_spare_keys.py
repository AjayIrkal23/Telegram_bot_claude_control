"""Letters that the keyboard of an X session lacks go over spare keys. The map of the keys belongs to the whole desktop,
so other viewers, another layout and a child that was killed must not turn one letter into another or swallow it."""
import os
import signal
import subprocess
from pathlib import Path

import pytest
from test_screen_world import PYTHON, XVFB, Desktop, needs, until
from test_screen_x11 import FIELD, SCREEN, click, text

from vpc.screen.stamp import Claims

pytestmark = needs(XVFB, PYTHON, "dbus-daemon", "setxkbmap")
KANNADA, FRENCH = "ಕಖ", "éñ"
SYMBOLS = """
from vpc.screen import xlib
print([code for code, meaning in xlib.symbols(xlib.connect()).items() if not any(meaning)])
"""


@pytest.fixture
def desk():
    with Desktop(x11=XVFB, screen="1280x720") as desk:
        yield desk


@pytest.fixture
def window(desk):
    return desk.window()


def typed(window, viewer, wanted: str) -> str:
    """What arrives in an empty field when he types `wanted`."""
    window.signal(signal.SIGUSR1)
    until(lambda: text(window) == "", what="an empty field")
    viewer.send("text", s=wanted)
    until(lambda: len(text(window)) >= len(wanted), 5, f"{len(wanted)} letters for {wanted}")
    return text(window)


def in_the_field(desk) -> tuple:
    """His phone and his computer, both in the same field."""
    both = desk.viewer(**SCREEN), desk.viewer(**SCREEN)
    for viewer in both:
        viewer.picture()
    click(both[0], *FIELD)
    return both


def empty(desk) -> list[int]:
    """The keys that nobody uses."""
    done = subprocess.run([PYTHON, "-c", SYMBOLS], env=desk.env, cwd=Path(__file__).resolve().parents[2],
                          capture_output=True, text=True, timeout=20)
    return eval(done.stdout)


CLAIMS = """
import sys
from vpc.screen.stamp import Claims
mine = Claims(sys.argv[1])
print(mine.take(9), flush=True)
input()
"""


def test_a_key_belongs_to_one_child_until_that_ends(tmp_path):
    """Also when both look for a spare key in the same moment."""
    mine = Claims(str(tmp_path))
    with subprocess.Popen([PYTHON, "-c", CLAIMS, tmp_path], cwd=Path(__file__).resolve().parents[2], text=True,
                          stdin=subprocess.PIPE, stdout=subprocess.PIPE) as other:
        assert other.stdout.readline() == "True\n"
        assert not mine.take(9) and mine.others(9)
        assert mine.take(10) and not mine.others(10)
        other.kill()
    assert mine.take(9) and not mine.others(9)


def test_two_viewers_never_get_each_others_letters(desk, window):
    phone, computer = in_the_field(desk)
    for _ in range(2):                          # the second time each key has its letter already
        assert typed(window, phone, KANNADA) == KANNADA
        assert typed(window, computer, FRENCH) == FRENCH
    assert typed(window, computer, KANNADA) == KANNADA


def test_who_leaves_takes_no_letters_along(desk, window):
    phone, computer = in_the_field(desk)
    assert typed(window, phone, KANNADA) == KANNADA and typed(window, computer, FRENCH) == FRENCH
    assert phone.end() == 0
    assert typed(window, computer, FRENCH) == FRENCH and typed(window, computer, KANNADA) == KANNADA


def test_another_layout_takes_the_spare_keys_back(desk, window):
    viewer, _ = in_the_field(desk)
    assert typed(window, viewer, KANNADA + "é") == KANNADA + "é"
    for layout in ("de", "us"):
        subprocess.run(["setxkbmap", layout], env=desk.env, check=True, timeout=10)
        assert typed(window, viewer, KANNADA + "éß") == KANNADA + "éß"


def test_the_layout_is_whole_again_afterwards(desk, window):
    """Also when the child was killed: else each time a few spare keys fewer are left, until none is."""
    before = empty(desk)
    phone, computer = in_the_field(desk)
    typed(window, phone, KANNADA)
    typed(window, computer, FRENCH)
    assert len(empty(desk)) == len(before) - 4
    os.killpg(phone.process.pid, signal.SIGKILL)
    until(lambda: len(empty(desk)) == len(before) - 2, what="the keys of the one that was killed")
    assert computer.end() == 0
    assert empty(desk) == before


def test_a_killed_child_leaves_the_keys_of_another_layout_alone(desk, window):
    """A key that he had lent out has a letter of its own in this layout."""
    viewer, _ = in_the_field(desk)
    typed(window, viewer, KANNADA)
    taken = [code for code in empty(desk)]
    subprocess.run(["setxkbmap", "us"], env=desk.env, check=True, timeout=10)
    lent = min(set(empty(desk)) - set(taken))
    subprocess.run(["xmodmap", "-e", f"keycode {lent} = z Z"], env=desk.env, check=True, timeout=10)
    os.killpg(viewer.process.pid, signal.SIGKILL)
    viewer.process.wait()
    second = desk.viewer(**SCREEN)              # when this one is there, the keeper of the other one has long ended
    second.picture()
    assert lent not in empty(desk)


def test_without_a_spare_key_it_goes_over_the_clipboard(desk, window):
    for code in empty(desk):
        subprocess.run(["xmodmap", "-e", f"keycode {code} = F20"], env=desk.env, check=True, timeout=10)
    viewer, _ = in_the_field(desk)
    assert typed(window, viewer, "a " + KANNADA) == "a " + KANNADA


def test_the_last_letters_arrive_although_he_leaves_at_once(desk, window):
    """What still waits for its keys goes in before they are taken back, and in the order in which he typed it."""
    viewer, _ = in_the_field(desk)
    for part in (KANNADA, "a", FRENCH, "\n", "b"):
        viewer.send("text", s=part)
    viewer.process.stdin.close()
    assert viewer.process.wait(3) == 0
    until(lambda: len(text(window)) >= 6, what="the letters that still waited")
    assert text(window) == KANNADA + "a" + FRENCH + "b"
