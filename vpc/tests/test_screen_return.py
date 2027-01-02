"""The moment after a pause or a change of the monitors, on a private GNOME Shell: what he does then arrives where he
means it, or nowhere."""
import time

import pytest
from test_screen_mutter import layout, text, watching
from test_screen_world import PYTHON, Desktop, awake, needs, until

pytestmark = needs(PYTHON, "gnome-shell", "dbus-daemon", "pipewire", "wireplumber", "gdbus")


@pytest.fixture
def desk():
    with Desktop(monitors=["1280x720", "1024x768"]) as desk:
        yield desk


def click(viewer):
    viewer.send("btn", b=0, down=True)
    viewer.send("btn", b=0, down=False)


def test_a_click_right_after_the_return_never_lands_at_the_old_place(desk):
    """Mutter takes no movement before the new capture runs, but it would take the button."""
    window = desk.window()
    viewer = watching(desk, window)
    until(lambda: viewer.send("mv", x=0.25, y=0.25) and any(one["x"] > 100 for one in window.lines(ev="move")))
    for _ in range(3):
        viewer.send("pause")
        viewer.send("resume")
        viewer.send("mv", x=0.75, y=0.75)
        click(viewer)
        time.sleep(1.5)

    def places():
        return [round(one["x"] / viewer.wide, 2) for one in window.lines(ev="button", down=True)]
    until(lambda: click(viewer) or places(), what="a click")
    assert set(places()) == {0.75}


def test_a_text_after_the_layout_has_changed(desk):
    window = desk.window()
    viewer = watching(desk, window)
    count = len(viewer.pictures)
    layout(desk, ("Meta-1", 0), ("Meta-0", 1024))           # each at the other side, so the capture starts again
    until(lambda: any(one["key"] for one in viewer.pictures[count:]), what="a picture after the change")
    awake(viewer, window)
    viewer.send("text", s="here")
    until(lambda: text(window) == "here")
    assert not viewer.of("closed")
