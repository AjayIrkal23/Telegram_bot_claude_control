"""The real child on a private GNOME Shell without a monitor of its own (ui-screen.md 5, 6): mercy's half. Own D-Bus,
own PipeWire, own home; nothing of it reaches the real desktop."""
import asyncio
import json
import os
import signal
import subprocess
import time

import pytest
from test_screen_world import PYTHON, Desktop, needs, until

from vpc.screen.capture import Capture

pytestmark = needs(PYTHON, "gnome-shell", "dbus-daemon", "pipewire", "wireplumber", "gdbus")
FIELD, GROUND = (0.2, 0.02), (0.5, 0.5)
LIGHT, DARK = 217, 31
DISPLAYS = "org.gnome.Mutter.DisplayConfig", "/org/gnome/Mutter/DisplayConfig"


@pytest.fixture
def desk():
    with Desktop(monitors=["1280x720", "1024x768"]) as desk:
        yield desk


@pytest.fixture
def window(desk):
    return desk.window()


def text(window) -> str:
    return (window.lines(ev="text") or [{"text": ""}])[-1]["text"]


def keys(window) -> list[tuple]:
    return [(one["name"], one["down"]) for one in window.lines(ev="key")]


def watching(desk, window, **config):
    """A viewer of the monitor on which the window is."""
    wide = window.lines(ev="ready")[0]["w"]
    viewer = desk.viewer(monitor="Meta-0" if wide == 1280 else "Meta-1", **config)
    viewer.wide, viewer.high = (1280, 720) if wide == 1280 else (1024, 768)
    viewer.picture()
    return viewer


def layout(desk, *monitors):
    """monitors: (connector, x); the others are switched off"""
    given = [list(one) for one in monitors]
    code = f"""
import gi
from gi.repository import Gio, GLib
bus = Gio.bus_get_sync(Gio.BusType.SESSION)
where = "{DISPLAYS[0]}", "{DISPLAYS[1]}", "{DISPLAYS[0]}"
serial, there, *_ = bus.call_sync(*where, "GetCurrentState", None, None, 0, -1, None).unpack()
modes = {{one[0][0]: one[1] for one in there}}
wanted = [(x, 0, 1.0, 0, n == 0, [(name, modes[name][0][0], {{}})]) for n, (name, x) in enumerate({given!r})]
bus.call_sync(*where, "ApplyMonitorsConfig", GLib.Variant("(uua(iiduba(ssa{{sv}}))a{{sv}})", (serial, 1, wanted, {{}})),
              None, 0, -1, None)
"""
    done = subprocess.run([PYTHON, "-c", code], env=desk.env, capture_output=True, text=True, timeout=20)
    assert done.returncode == 0, done.stderr


def test_picture_mouse_and_wheel(desk, window):
    viewer = watching(desk, window)
    video = viewer.wait("video")
    assert (video["w"], video["h"], video["cursor"]) == (viewer.wide, viewer.high, "frame")
    assert video["codec"].startswith("avc1.") and viewer.pictures[0]["key"] == 1
    assert abs(viewer.seen(GROUND)[-1]["colours"][0][0] - LIGHT) < 8
    at = viewer.send("mv", x=0.5, y=0.25)
    viewer.send("btn", b=0, down=True)
    viewer.send("btn", b=0, down=False)
    down = until(lambda: window.lines(ev="button", down=True))[0]
    assert down["number"] == 1
    assert abs(down["x"] - viewer.wide / 2) <= 1 and abs(down["y"] - viewer.high / 4) <= 1
    dark = until(lambda: [one for one in viewer.seen(GROUND) if one["at"] > at and one["colours"][0][0] < 60])
    assert abs(dark[-1]["colours"][0][0] - DARK) < 8                # a dark ground stays as dark as it was
    for number in (2, 1, 3, 4):
        viewer.send("btn", b=number, down=True)
        viewer.send("btn", b=number, down=False)
    until(lambda: len(window.lines(ev="button", down=False)) == 5)
    assert [one["number"] for one in window.lines(ev="button", down=True)] == [1, 3, 2, 8, 9]
    for dy in (40, 40, 40):
        viewer.send("wheel", dx=0, dy=dy, unit="px")
    until(lambda: window.lines(ev="wheel"))
    time.sleep(0.2)
    assert [one["delta"] for one in window.lines(ev="wheel")] == [[0, 1]]


def test_keys_and_letters(desk, window):
    viewer = watching(desk, window)
    viewer.send("key", code="KeyA", down=True)
    until(lambda: text(window) == "a")
    assert [name for name, _ in keys(window) if name in ("Super_L", "Escape")] == []     # Deskflow is not here
    viewer.send("key", code="KeyA", down=False)
    viewer.send("key", code="ShiftLeft", down=True)
    viewer.send("key", code="KeyB", down=True)
    viewer.send("key", code="KeyB", down=False)
    viewer.send("key", code="ShiftLeft", down=False)
    until(lambda: text(window) == "aB")

    for wanted in ("Hi! @Z ~|{}", "é€ñ ಕನ್ನಡ हि 😀", "ಕ"):
        window.signal(signal.SIGUSR1)
        until(lambda: text(window) == "")
        viewer.send("text", s=wanted)
        until(lambda wanted=wanted: text(window) == wanted, what=wanted)
    for letter in "ನಡ!":                         # one after the other through one clipboard
        viewer.send("text", s=letter)
    until(lambda: text(window) == "ಕನಡ!")
    viewer.send("tap", code="KeyA", mods=["ControlLeft"])
    viewer.send("paste", s="pasted ಕ 😀")
    until(lambda: text(window) == "pasted ಕ 😀")
    viewer.send("copy")
    assert viewer.wait("clip")["text"] == "pasted ಕ 😀"
    window.signal(signal.SIGUSR2)
    until(lambda: window.lines(ev="copied"))
    viewer.said.clear()
    viewer.send("copy")
    assert viewer.wait("clip")["text"] == "from the window é"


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


@pytest.mark.parametrize("how", ["SIGTERM", "SIGKILL", "silence", "pause", "hold"])
def test_nothing_stays_pressed(desk, window, how):
    viewer = watching(desk, window)
    viewer.send("mv", x=0.5, y=0.5)
    viewer.send("key", code="ShiftLeft", down=True)
    viewer.send("key", code="KeyA", down=True)
    viewer.send("btn", b=0, down=True)
    until(lambda: window.lines(ev="button", down=True) and ("A", True) in keys(window))
    if how == "SIGTERM":
        assert viewer.end() == 0
    elif how == "SIGKILL":
        os.killpg(viewer.process.pid, signal.SIGKILL)
    elif how == "silence":
        viewer.ack = False
    elif how == "hold":
        viewer.send("hold", on=True)
        assert viewer.wait("control", granted=False)["reason"] == "face_guard"
    else:
        viewer.send(how)
    other = watching(desk, window)
    time.sleep(3 if how == "silence" else 0.5)
    window.signal(signal.SIGUSR1)
    other.send("key", code="KeyB", down=True)
    other.send("key", code="KeyB", down=False)
    until(lambda: text(window) == "b", what="a small b: no Shift is held any more")
    until(lambda: window.lines(ev="button", down=False))


def test_pause_resume_and_a_still_screen(desk):
    services = desk.services("session")
    viewer = desk.viewer(monitor="Meta-1")
    viewer.picture()
    until(lambda: services.lines(call="Inhibit"))
    time.sleep(2.5)                             # GNOME finishes painting
    count = len(viewer.pictures)
    time.sleep(1.5)
    assert len(viewer.pictures) <= count + 1    # nothing moves, nothing is sent
    viewer.send("pause")
    until(lambda: viewer.reports)
    until(lambda: services.lines(call="Uninhibit", args=[7]))
    count = len(viewer.pictures)
    viewer.send("keyframe")
    viewer.send("mv", x=0.3, y=0.3)
    time.sleep(1)
    assert len(viewer.pictures) == count
    viewer.send("resume")
    assert until(lambda: viewer.pictures[count:])[0]["key"] == 1
    assert [one["t"] for one in viewer.reports] == ["pause", "resume"] and len(services.lines(call="Inhibit")) == 2


def test_the_layout_changes_in_the_middle(desk):
    """The other monitor goes, this one moves, gets another size, and goes at last. The viewer stays until then."""
    viewer = desk.viewer(monitor="Meta-1", codecs=["vp8"])
    viewer.picture()
    assert viewer.wait("video")["w"] == 1024
    layout(desk, ("Meta-1", 0))
    count = len(viewer.pictures)
    until(lambda: any(one["key"] for one in viewer.pictures[count:]), what="a picture at the new place")
    assert viewer.process.poll() is None and not viewer.of("closed")
    layout(desk, ("Meta-0", 0))
    assert viewer.wait("closed", 15)["reason"] == "monitor_gone" and viewer.process.wait(3) == 0


def test_a_locked_desktop_says_so(desk):
    services = desk.services("saver")            # the real one needs GDM, which is not here
    viewer = desk.viewer()
    viewer.picture()
    services.signal(signal.SIGUSR1)
    assert viewer.wait("closed")["reason"] == "locked" and viewer.process.wait(3) == 0
    again = desk.viewer()
    assert again.wait("closed")["reason"] == "locked" and not again.pictures


def test_gnome_ends(desk):
    viewer = desk.viewer()
    viewer.picture()
    os.kill(desk.pids["shell"], signal.SIGKILL)
    assert viewer.wait("closed")["reason"] == "logout" and viewer.process.wait(3) == 0
    again = desk.viewer()
    assert again.wait("closed")["reason"] == "logout"


def test_several_viewers_at_once(desk, window):
    """Both monitors, and one of them twice: his phone beside his computer."""
    wanted = ("Meta-0", 1280), ("Meta-1", 640), ("Meta-0", 640)
    viewers = [desk.viewer(monitor=name, maxw=wide) for name, wide in wanted]
    for viewer in viewers:
        viewer.picture()
    assert [viewer.wait("video")["w"] for viewer in viewers] == [1280, 640, 640]
    assert viewers[1].end() == 0
    count = len(viewers[2].pictures)
    viewers[0].send("mv", x=0.4, y=0.6)
    until(lambda: len(viewers[2].pictures) > count, what="the pointer in the other picture")


def test_the_names_of_the_monitors(desk):
    out = subprocess.run(["busctl", "--user", "--json=short", "call", *DISPLAYS, DISPLAYS[0], "GetCurrentState"],
                         env=desk.env, capture_output=True, text=True).stdout
    from vpc.screen.monitors import from_mutter
    rows = from_mutter(json.loads(out)["data"])
    assert [(row["id"], row["x"], row["w"], row["h"]) for row in rows] == [("Meta-0", 0, 1280, 720),
                                                                          ("Meta-1", 1280, 1024, 768)]
