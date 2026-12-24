"""Deskflow passes mouse and keyboard of this PC on to a laptop, and Mutter hands it what he types from afar too. On the
private GNOME Shell of `test_screen_mutter.py`, with `laptop.py` in the place of Deskflow."""
import asyncio
import signal
import time

import pytest
from test_screen_mutter import keys, text, watching
from test_screen_world import PYTHON, Desktop, needs, until

from vpc.screen.capture import Capture

pytestmark = needs(PYTHON, "gnome-shell", "dbus-daemon", "pipewire", "wireplumber")


@pytest.fixture
def desk():
    with Desktop(monitors=["1280x720", "1024x768"]) as desk:
        yield desk


@pytest.fixture
def window(desk):
    return desk.window()


@pytest.mark.parametrize("captured", [False, None, True])
def test_deskflow_has_the_pointer(desk, window, captured):
    """While it passes mouse and keyboard on to the laptop, so would every key go that he types from afar."""
    laptop = desk.laptop()
    if captured is not False:                   # before the viewer comes: only the agent knows, or nobody
        laptop.signal(signal.SIGUSR1)
        until(lambda: laptop.lines(ev="Activated"))
    viewer = watching(desk, window, captured=captured)
    if captured is False:                       # in the middle: the child hears it itself
        laptop.signal(signal.SIGUSR1)
        until(lambda: laptop.lines(ev="Activated"))
    time.sleep(0.2)
    viewer.send("text", s="secret")
    until(lambda: text(window) == "secret")
    assert laptop.lines(ev="Deactivated") and "Escape" not in [name for name, _ in keys(window)]
    assert [one["t"] for one in viewer.reports] == ["freed"]
    viewer.send("text", s="!")
    until(lambda: text(window) == "secret!")
    assert len(viewer.reports) == 1


def test_the_pointer_goes_to_the_laptop_while_he_drags(desk, window):
    """With Ctrl held, as for a copy of a file. The releases have to arrive here, or both stay down on this PC."""
    viewer = watching(desk, window)
    # Out of the corner, which holds the first movement; and GTK tells the last one only when another follows.
    until(lambda: viewer.send("mv", x=0.5, y=0.5) and any(one["x"] > 600 for one in window.lines(ev="move")))
    laptop = desk.laptop()                      # now, because the pointer comes from its edge at first
    viewer.send("key", code="ControlLeft", down=True)
    viewer.send("btn", b=0, down=True)
    until(lambda: window.lines(ev="button", down=True))
    laptop.signal(signal.SIGUSR1)
    until(lambda: laptop.lines(ev="Activated"))
    time.sleep(0.2)
    viewer.send("btn", b=0, down=False)
    viewer.send("key", code="ControlLeft", down=False)
    until(lambda: window.lines(ev="button", down=False), what="the release of the button")
    viewer.send("tap", code="KeyB")
    until(lambda: text(window) == "b", what="a plain b: Ctrl is up")
    assert "Escape" not in [name for name, _ in keys(window)]


def test_the_agent_knows_who_has_the_pointer(desk):
    laptop = None

    async def run():
        async def env():
            return desk.env

        async def becomes(state):
            for _ in range(200):
                if capture.state is state:
                    return
                await asyncio.sleep(0.02)
            raise AssertionError(f"{state} never came")
        nonlocal laptop
        capture = Capture()
        assert capture.state is None
        watching = asyncio.ensure_future(capture.watch(env))
        await becomes(False)
        laptop = await asyncio.to_thread(desk.laptop)
        laptop.signal(signal.SIGUSR1)
        await becomes(True)
        late = Capture()                        # it began before this one listened
        also = asyncio.ensure_future(late.watch(env))
        await asyncio.wait_for(late.listening.wait(), 5)
        assert late.state is None
        late.freed()
        assert late.state is False
        laptop.end()                            # Deskflow is gone, and with it its hold
        await becomes(False)
        for one in (watching, also):
            one.cancel()
        await asyncio.gather(watching, also, return_exceptions=True)
    asyncio.run(run())
