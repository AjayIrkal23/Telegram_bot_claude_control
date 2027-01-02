"""When nothing may go in, nothing does (contracts 14.2, 14.4). The rules themselves are tested in test_screen_input.py;
here with the real child on a private X server, because a rule that nobody asks holds nothing back."""
import time

from test_screen_world import PYTHON, XVFB, Desktop, needs, until

pytestmark = needs(XVFB, PYTHON, "dbus-daemon")
SCREEN = {"monitor": "screen", "codecs": ["vp8"]}


def all_of_it(viewer):
    viewer.send("mv", x=0.5, y=0.5)
    viewer.send("btn", b=0, down=True)
    viewer.send("btn", b=0, down=False)
    viewer.send("wheel", dy=300, unit="px")
    viewer.send("tap", code="KeyA")
    viewer.send("text", s="b")
    viewer.send("paste", s="c")


def arrived(window) -> set[str]:
    return {one["ev"] for one in window.lines() if one["ev"] in ("button", "wheel", "key", "text")}


def test_face_guard_holds_from_the_first_moment():
    """It was locked before he came: the child learns that with its config, seconds before anything else is said."""
    with Desktop(x11=XVFB, screen="640x480") as desk:
        window = desk.window()
        viewer = desk.viewer(**SCREEN, hold=True)
        assert viewer.wait("control")["reason"] == "face_guard"
        viewer.picture()
        viewer.send("take_control")
        all_of_it(viewer)
        time.sleep(1)
        assert not arrived(window)
        viewer.send("hold", on=False)                               # from the agent
        viewer.wait("control", granted=True)
        all_of_it(viewer)
        until(lambda: arrived(window) >= {"button", "wheel", "key"}, what="the input")


def test_nothing_goes_in_during_a_pause():
    """He does not see what he would hit."""
    with Desktop(x11=XVFB, screen="640x480") as desk:
        window = desk.window()
        viewer = desk.viewer(**SCREEN)
        viewer.picture()
        viewer.send("pause")
        until(lambda: viewer.reports)
        all_of_it(viewer)
        time.sleep(1)
        assert not arrived(window)
        viewer.send("resume")
        all_of_it(viewer)
        until(lambda: arrived(window) >= {"button", "wheel", "key"}, what="the input")
