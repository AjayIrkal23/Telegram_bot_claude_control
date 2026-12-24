"""The real child on a private X server (Xvfb): girni's half (ui-screen.md 5, 6). A window writes down what reaches
it."""
import base64
import os
import signal
import struct
import subprocess
import time
import zlib

import pytest
from test_screen_world import PYTHON, XVFB, Desktop, needs, until

pytestmark = needs(XVFB, PYTHON, "xrandr", "dbus-daemon", "pipewire")
SCREEN = {"monitor": "screen", "codecs": ["vp8"]}
FIELD, GROUND = (0.2, 0.01), (0.5, 0.5)
LIGHT, DARK = 217, 31                           # the two colours of the window's ground


@pytest.fixture
def desk():
    with Desktop(x11=XVFB, screen="1280x720") as desk:
        yield desk


@pytest.fixture
def window(desk):
    return desk.window()


def click(viewer, x, y):
    viewer.send("mv", x=x, y=y)
    viewer.send("btn", b=0, down=True)
    viewer.send("btn", b=0, down=False)


def text(window) -> str:
    return (window.lines(ev="text") or [{"text": ""}])[-1]["text"]


def held(desk) -> list[int]:
    """X key codes and mouse buttons that are down, asked by somebody who has nothing to do with the child."""
    code = ("import ctypes as c;from vpc.screen import xlib as x;d=x.connect();m=(c.c_char*32)();"
            "x.X.XQueryKeymap(d,m);r,h=x.UL(),x.UL();n=[x.I() for _ in range(4)];s=x.U();"
            "x.X.XQueryPointer(d,x.X.XDefaultRootWindow(d),*map(c.byref,(r,h,*n,s)));"
            "print([k for k in range(256) if m[k//8][0]>>(k%8)&1]+[b for b in range(5) if s.value>>(8+b)&1])")
    root = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
    return eval(subprocess.run([PYTHON, "-c", code], env=desk.env, cwd=root, capture_output=True, text=True).stdout)


def xrandr(desk, *args):
    subprocess.run(["xrandr", *args], env=desk.env, check=True, capture_output=True, timeout=10)


def test_picture_and_input(desk, window):
    viewer = desk.viewer(**SCREEN)
    video = viewer.wait("video")
    assert (video["codec"], video["w"], video["h"], video["monitor"], video["cursor"]) == ("vp8", 1280, 720, "screen",
                                                                                           "client")
    assert viewer.wait("control")["granted"] is True
    assert abs(viewer.seen(GROUND)[-1]["colours"][0][0] - LIGHT) < 8

    at = viewer.send("mv", x=0.5, y=0.25)
    viewer.send("btn", b=0, down=True)
    viewer.send("btn", b=0, down=False)
    down = until(lambda: window.lines(ev="button", down=True))[0]
    assert (down["number"], down["x"], down["y"]) == (1, round(0.5 * 1279), round(0.25 * 719))
    dark = until(lambda: [one for one in viewer.seen(GROUND) if one["at"] > at and one["colours"][0][0] < 60])
    assert abs(dark[-1]["colours"][0][0] - DARK) < 8                # and a dark ground stays as dark as it was

    for number in (2, 1, 3, 4):
        viewer.send("btn", b=number, down=True)
        viewer.send("btn", b=number, down=False)
    until(lambda: len(window.lines(ev="button", down=False)) == 5)
    assert [one["number"] for one in window.lines(ev="button", down=True)] == [1, 3, 2, 8, 9]
    for dy in (40, 40, 40):
        viewer.send("wheel", dx=0, dy=dy, unit="px")
    viewer.send("wheel", dx=-100, dy=-100, unit="px")
    until(lambda: len(window.lines(ev="wheel")) >= 3)
    assert [one["way"] for one in window.lines(ev="wheel")] == ["down", "up", "left"]


def test_keys_and_letters(desk, window):
    viewer = desk.viewer(**SCREEN)
    viewer.picture()
    click(viewer, *FIELD)
    viewer.send("key", code="KeyA", down=True)
    time.sleep(1.2)                             # the X server repeats a held key after half a second
    viewer.send("key", code="KeyA", down=False)
    viewer.send("key", code="ShiftLeft", down=True)
    viewer.send("key", code="KeyB", down=True)
    viewer.send("key", code="ShiftLeft", down=False)
    until(lambda: text(window) == "aB")
    keys = [(one["name"], one["down"]) for one in window.lines(ev="key")]
    assert keys == [("a", True), ("a", False), ("Shift_L", True), ("B", True), ("B", False), ("Shift_L", False)]

    many = "".join(chr(code) for code in range(0x0C85, 0x0CB9) if chr(code).isalpha())[:40]
    for wanted in ("Hi! @Z é€ñ ಕನ್ನಡ हि 😀 ok", many + " end", "x" * 30 + many * 2):
        window.signal(signal.SIGUSR1)
        until(lambda: text(window) == "")
        viewer.send("text", s=wanted)
        until(lambda wanted=wanted: text(window) == wanted, what=wanted)
    viewer.send("tap", code="KeyA", mods=["ControlLeft"])
    viewer.send("paste", s="through the clipboard ಕ 😀")
    until(lambda: text(window) == "through the clipboard ಕ 😀")
    window.signal(signal.SIGUSR2)
    until(lambda: window.lines(ev="copied"))
    viewer.send("copy")
    assert viewer.wait("clip")["text"] == "from the window é"


def test_pointer_shape_and_place(desk, window):
    viewer = desk.viewer(**SCREEN)
    shape = viewer.wait("cursor")
    picture = base64.urlsafe_b64decode(shape["png"] + "==")
    wide, high = struct.unpack(">II", picture[16:24])
    assert picture[:4] == b"\x89PNG" and 0 <= shape["hx"] < wide <= 128 and 0 <= shape["hy"] < high
    rows = zlib.decompress(picture[picture.index(b"IDAT") + 4:-16])
    assert len(rows) == high * (1 + 4 * wide) and max(rows[4::4]) == 255
    viewer.wait("pointer")                      # where it stands at the start
    viewer.said.clear()
    viewer.send("mv", x=0.5, y=0.01)            # over the field it is another one
    viewer.wait("cursor")
    time.sleep(0.2)
    assert not viewer.of("pointer")             # he knows where he has put it
    other = desk.viewer(**SCREEN)
    other.picture()
    other.send("mv", x=0.25, y=0.75)
    moved = viewer.wait("pointer")
    assert (round(moved["x"], 2), round(moved["y"], 2)) == (0.25, 0.75)


def test_a_still_screen_sends_nothing(desk):
    viewer = desk.viewer(**SCREEN)
    viewer.picture()
    time.sleep(1.5)
    count = len(viewer.pictures)
    time.sleep(2)
    assert len(viewer.pictures) == count
    viewer.send("keyframe")
    assert until(lambda: viewer.pictures[count:])[0]["key"] == 1


@pytest.mark.parametrize("how", ["SIGTERM", "SIGKILL", "end of input", "silence", "pause", "release"])
def test_nothing_stays_pressed(desk, window, how):
    viewer = desk.viewer(**SCREEN)
    viewer.picture()
    viewer.send("mv", x=0.5, y=0.5)
    viewer.send("key", code="ShiftLeft", down=True)
    viewer.send("btn", b=0, down=True)
    until(lambda: held(desk) == [50, 0])
    began = time.monotonic()
    if how == "SIGTERM":
        assert viewer.end() == 0
    elif how == "SIGKILL":                      # a fault in a driver looks the same from outside
        os.killpg(viewer.process.pid, signal.SIGKILL)
    elif how == "end of input":
        viewer.process.stdin.close()
        assert viewer.process.wait(2) == 0
    elif how == "silence":
        viewer.ack = False
    else:
        viewer.send(how)
    until(lambda: held(desk) == [], 4)
    assert (1.5 if how == "silence" else 0) < time.monotonic() - began < 3
    assert [one["down"] for one in window.lines(ev="button")] == [True, False]


def test_another_size_in_the_middle(desk, window):
    viewer = desk.viewer(**SCREEN)
    viewer.picture()
    xrandr(desk, "--newmode", "small", "38.25", "800", "832", "912", "1024", "600", "603", "607", "624")
    xrandr(desk, "--addmode", "screen", "small")
    xrandr(desk, "--output", "screen", "--mode", "small")
    video = viewer.wait("video", w=800)
    assert video["h"] == 600 and viewer.process.poll() is None and not viewer.of("closed")
    count = len(viewer.pictures)
    viewer.send("keyframe")
    assert until(lambda: viewer.pictures[count:])[0]["key"] == 1
    viewer.send("mv", x=1, y=1)
    until(lambda: any((one["x"], one["y"]) == (799, 599) for one in window.lines(ev="move")))
    xrandr(desk, "--output", "screen", "--mode", "1280x720")
    until(lambda: len(viewer.of("video", w=1280)) == 2)


def test_each_viewer_sees_and_controls_his_own_monitor(desk, window):
    """Two monitors side by side on one X screen, as xrandr lists them."""
    xrandr(desk, "--setmonitor", "left", "400/100x720/190+0+0", "screen")
    xrandr(desk, "--setmonitor", "right", "880/200x720/190+400+0", "none")
    left, right = (desk.viewer(**SCREEN | {"monitor": name}) for name in ("left", "right"))
    for viewer, wide in ((left, 400), (right, 880)):
        viewer.picture()
        assert viewer.wait("video")["w"] == wide
    for viewer, x in ((right, 400), (left, 0)):
        viewer.send("mv", x=0, y=0.5)
        until(lambda x=x: any(one["x"] == x for one in window.lines(ev="move")), what=f"the pointer at {x}")
    xrandr(desk, "--delmonitor", "right")
    xrandr(desk, "--delmonitor", "left")
    gone = desk.viewer(**SCREEN | {"monitor": "right"})
    assert gone.wait("closed")["reason"] == "monitor_gone"


def test_the_x_server_ends(desk):
    viewer = desk.viewer(**SCREEN)
    viewer.picture()
    os.kill(desk.pids["x"], signal.SIGKILL)
    assert viewer.wait("closed")["reason"] == "logout"
    viewer.process.wait(5)


def test_a_monitor_that_is_not_there(desk):
    viewer = desk.viewer(monitor="DP-9")
    assert viewer.wait("closed")["reason"] == "monitor_gone" and viewer.process.wait(3) == 0


def test_a_locked_desktop_says_so(desk):
    services = desk.services("saver")
    viewer = desk.viewer(**SCREEN)
    viewer.picture()
    services.signal(signal.SIGUSR1)
    assert viewer.wait("closed")["reason"] == "locked" and viewer.process.wait(3) == 0
    again = desk.viewer(**SCREEN)
    assert again.wait("closed")["reason"] == "locked" and not again.pictures


def test_somebody_sits_at_a_shared_pc(desk, window):
    """Looking only, a notice, and the first tap on Take control shows that somebody works there."""
    services = desk.services("notes", "session")
    viewer = desk.viewer(**SCREEN, view_only=True, notice=True)
    assert viewer.wait("control")["reason"] == "view_only"
    viewer.picture()
    assert "watching" in until(lambda: services.lines(call="Notify"))[0]["args"][4]
    assert viewer.wait("presence")["local_input"] is False
    viewer.send("tap", code="KeyA")
    other = desk.viewer(**SCREEN)               # his second device is not somebody at the desk
    other.picture()
    for step in range(20):
        other.send("mv", x=0.3 + step / 100, y=0.5)
        time.sleep(0.05)
    time.sleep(1.2)
    assert not viewer.of("presence", local_input=True) and not window.lines(ev="key")
    subprocess.run([PYTHON, "-c", "import time;from vpc.screen.xlib import *;d=connect();"
                    "[(TEST.XTestFakeMotionEvent(d,-1,300+n,300,0),X.XSync(d,0),time.sleep(.05)) for n in range(5)]"],
                   env=desk.env, cwd=os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))))
    viewer.wait("presence", local_input=True)   # another remote tool, while nobody of us put anything in
    viewer.send("take_control")
    assert viewer.wait("control", reason="local_user")["granted"] is False
    viewer.send("tap", code="KeyA")
    viewer.send("take_control")
    viewer.wait("control", granted=True)
    assert not window.lines(ev="key")
    viewer.send("tap", code="KeyB")
    until(lambda: [one["name"] for one in window.lines(ev="key", down=True)] == ["b"])
    viewer.end()
    assert "Nobody" in until(lambda: services.lines(call="Notify")[1:])[0]["args"][4]
