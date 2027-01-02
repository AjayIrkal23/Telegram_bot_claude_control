"""Whatever goes wrong, the app learns that it is over and why, and the child ends (contracts 14.1). With the real child
on a private X server."""
import os
import signal

import pytest
from test_screen_world import PYTHON, XVFB, Desktop, needs, until

pytestmark = needs(XVFB, PYTHON, "dbus-daemon")
SCREEN = {"monitor": "screen", "codecs": ["vp8"]}
FAILS = """
from vpc.screen import x11
real, starts = x11.Screen.start, [0]
def start(self):
    starts[0] += 1
    if starts[0] == {nth}:
        raise OSError("the picture cannot be taken")
    real(self)
x11.Screen.start = start
"""
KEEPS = """
from vpc.screen import x11_input
real = x11_input.Hands.key
def key(self, code, down):
    if not down:
        raise OSError("the key cannot be let go")
    real(self, code, down)
x11_input.Hands.key = key
"""


@pytest.mark.parametrize("nth", [1, 2])
def test_a_start_that_fails_says_so_and_ends(nth):
    """Something that nobody foresaw: the app must not wait for a picture that never comes."""
    with Desktop(x11=XVFB, screen="640x480") as desk:
        viewer = desk.viewer(patch=FAILS.format(nth=nth), **SCREEN)
        if nth == 2:                                                # after a pause the capture starts again
            viewer.picture()
            viewer.send("pause")
            viewer.send("resume")
        assert viewer.wait("closed")["reason"] == "stopped" and viewer.process.wait(3) == 0


def test_he_learns_why_although_a_key_cannot_be_let_go():
    with Desktop(x11=XVFB, screen="640x480") as desk:
        services, window = desk.services("saver"), desk.window()
        viewer = desk.viewer(patch=KEEPS, **SCREEN)
        viewer.picture()
        viewer.send("key", code="ShiftLeft", down=True)
        until(lambda: window.lines(ev="key", down=True))
        services.signal(signal.SIGUSR1)
        assert viewer.wait("closed")["reason"] == "locked" and viewer.process.wait(3) == 0


def test_he_learns_that_the_session_is_over_also_after_a_paste():
    """The first paste loads GTK, which has a last word of its own for a server that goes: it ends the child unsaid."""
    with Desktop(x11=XVFB, screen="640x480") as desk:
        window = desk.window()
        viewer = desk.viewer(**SCREEN)
        viewer.picture()
        viewer.send("paste", s="x")
        until(lambda: window.lines(ev="text", text="x"), what="the paste")
        os.kill(desk.pids["x"], signal.SIGKILL)
        assert viewer.wait("closed")["reason"] == "logout"
        viewer.process.wait(5)
