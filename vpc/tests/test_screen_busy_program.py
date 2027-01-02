"""A program that is busy for a moment fetches the clipboard late. What he types or pastes meanwhile goes over the same
clipboard and must not take the place of what the program has not fetched yet."""
import signal
import time

import pytest
from test_screen_mutter import text, watching
from test_screen_world import PYTHON, XVFB, Desktop, awake, needs, until
from test_screen_x11 import FIELD, SCREEN, click

BUSY = 0.7                                      # seconds, on a PC with much to do an everyday thing
on_wayland = needs(PYTHON, "gnome-shell", "dbus-daemon", "pipewire", "wireplumber")


@pytest.fixture
def window_and_viewer():
    with Desktop(monitors=["1280x720"]) as desk:
        window = desk.window()
        viewer = watching(desk, window)
        awake(viewer, window)
        yield window, viewer


def while_busy(window, viewer, what: str, texts: str):
    window.signal(signal.SIGSTOP)
    for one in texts:
        viewer.send(what, s=one)
    time.sleep(BUSY)
    window.signal(signal.SIGCONT)
    until(lambda: len(text(window)) == len(texts), what="the texts")
    assert text(window) == texts


@on_wayland
@pytest.mark.parametrize("what", ["text", "paste"])
def test_on_wayland(window_and_viewer, what):
    """Each letter that the layout lacks goes this way, and the letter after it may come from a key."""
    while_busy(*window_and_viewer, what, "ನಡa")


@on_wayland
def test_what_takes_no_text_holds_him_up_only_once(window_and_viewer):
    """In a terminal Ctrl+V means something else, so nobody ever fetches the letter."""
    window, viewer = window_and_viewer
    window.signal(signal.SIGSTOP)
    for _ in range(9):
        viewer.send("text", s="ನ")
    viewer.send("mv", x=0.5, y=0.5)
    viewer.send("btn", b=0, down=True)
    time.sleep(4)
    window.signal(signal.SIGCONT)
    until(lambda: window.lines(ev="button", down=True), 6, "the click after nine letters")


GIVES_UP = """
from vpc.screen import mutter_input
real, once = mutter_input.read_all, [b""]
mutter_input.read_all = lambda *given: once.pop() if once else real(*given)
"""


@on_wayland
def test_a_copy_while_the_clipboard_changes_hands():
    """The owner before closes the pipe with nothing in it: seen in 3 of 300 copies right after a Ctrl+C at the PC."""
    with Desktop(monitors=["1280x720"]) as desk:
        window = desk.window()
        viewer = watching(desk, window, patch=GIVES_UP)
        awake(viewer, window)
        window.signal(signal.SIGUSR2)
        until(lambda: window.lines(ev="copied"))
        viewer.send("copy")
        assert viewer.wait("clip")["text"] == "from the window é"


@needs(XVFB, PYTHON, "dbus-daemon")
def test_on_x11():
    with Desktop(x11=XVFB, screen="1280x720") as desk:
        window = desk.window()
        viewer = desk.viewer(**SCREEN)
        viewer.picture()
        click(viewer, *FIELD)
        while_busy(window, viewer, "paste", "ನಡ")
