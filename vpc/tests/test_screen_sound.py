"""Listening to the PC (contracts 14.2) with a sound server of its own that has two silent outputs and no microphone."""
import subprocess

import pytest
from test_screen_world import PYTHON, XVFB, Desktop, needs, until

pytestmark = needs(XVFB, PYTHON, "dbus-daemon", "pipewire", "wireplumber", "pipewire-pulse", "wpctl")
SCREEN = {"monitor": "screen", "codecs": ["vp8"]}
TONE = """
import gi
gi.require_version("Gst", "1.0")
from gi.repository import Gst, GLib
Gst.init(None)
pipe = Gst.parse_launch("audiotestsrc freq=440 ! audioconvert ! pulsesink device=one")
pipe.set_state(Gst.State.PLAYING)
GLib.MainLoop().run()
"""


def outputs(desk) -> dict:
    out = subprocess.run(["wpctl", "status", "-n"], env=desk.env, capture_output=True, text=True).stdout
    return {name: line.split(".")[0].split()[-1] for line in out.splitlines() for name in ("one", "two")
            if f" {name} " in line and "vol:" in line}


def choose(desk, name):
    number = until(lambda: outputs(desk).get(name), 8, f"the output {name}")
    subprocess.run(["wpctl", "set-default", number], env=desk.env, check=True)


@pytest.fixture
def desk():
    with Desktop(x11=XVFB, screen="640x480", sinks=["one", "two"]) as desk:
        choose(desk, "one")
        desk.tone = subprocess.Popen([PYTHON, "-c", TONE], env=desk.env)
        yield desk
        desk.tone.kill()
        desk.tone.wait()


def loud(viewer, count=25) -> bool:
    """The last packets hold a tone; silence makes packets of 3 bytes."""
    last = viewer.sound[-count:]
    return len(last) == count and sum(len(one["data"]) for one in last) / count > 40


def test_listen_and_stop(desk):
    viewer = desk.viewer(**SCREEN)
    viewer.picture()
    assert not viewer.sound                                         # nothing is heard until he taps
    viewer.send("audio", on=True)
    until(lambda: loud(viewer), 10, "the tone")
    assert [one["on"] for one in viewer.reports if one["t"] == "audio"] == [True]
    seqs = [one["seq"] for one in viewer.sound]
    assert seqs == list(range(1, len(seqs) + 1)) and all(one["kind"] == 2 for one in viewer.sound)
    span = viewer.sound[-1]["ms"] - viewer.sound[0]["ms"]
    assert 15 < span / (len(viewer.sound) - 1) < 25                 # 20 ms each
    viewer.send("audio", on=True)                                   # again: nothing new, no second line in the log
    viewer.send("audio", on=False)
    until(lambda: len(viewer.reports) == 2)
    count = len(viewer.sound)
    viewer.send("keyframe")
    viewer.picture(2)
    assert len(viewer.sound) <= count + 5 and viewer.reports[-1]["on"] is False


def test_it_follows_another_output(desk):
    viewer = desk.viewer(**SCREEN, audio=True)
    until(lambda: loud(viewer), 10, "the tone")
    choose(desk, "two")                                             # nothing plays there
    until(lambda: not loud(viewer), 12, "the silence of the other output")
    choose(desk, "one")
    until(lambda: loud(viewer), 12, "the tone again")
    assert [one["on"] for one in viewer.reports] == [True]


def test_a_pause_is_silent_and_a_resume_is_not(desk):
    viewer = desk.viewer(**SCREEN, audio=True)
    until(lambda: loud(viewer), 10, "the tone")
    viewer.send("pause")
    until(lambda: [one["t"] for one in viewer.reports] == ["audio", "audio", "pause"])
    count = len(viewer.sound)
    viewer.send("resume")
    until(lambda: len(viewer.sound) > count + 25 and loud(viewer), 10, "the tone after the pause")


def test_a_pc_without_a_sound_server():
    with Desktop(x11=XVFB, screen="640x480") as desk:
        viewer = desk.viewer(**SCREEN)
        viewer.picture()
        viewer.send("audio", on=True)
        assert viewer.wait("error")["code"] == "no_sound"
        assert not viewer.reports and viewer.process.poll() is None
