"""Listening to the PC (contracts 14.2) with a sound server of its own that has two silent outputs: pipewire-pulse, or
PulseAudio on an Ubuntu that plays through it."""
import os
import shutil
import subprocess
import time
from pathlib import Path

import pytest
from test_screen_world import PYTHON, XVFB, Desktop, needs, until

SERVER = "pipewire-pulse" if shutil.which("pipewire-pulse") else "pulseaudio"
pytestmark = needs(XVFB, PYTHON, "dbus-daemon", "pactl", SERVER)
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


def pactl(desk, *args) -> str:
    return subprocess.run(["pactl", *args], env=desk.env, capture_output=True, text=True, timeout=10).stdout


def names(desk, what: str) -> list[str]:
    return [line.split("\t")[1] for line in pactl(desk, "list", "short", what).splitlines()]


def choose(desk, name):
    until(lambda: name in names(desk, "sinks"), 8, f"the output {name}")
    pactl(desk, "set-default-sink", name)


@pytest.fixture
def desk(request):
    with Desktop(x11=XVFB, screen="640x480", sinks=["one", "two"], mic=getattr(request, "param", False)) as desk:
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


def recorded(desk) -> list[str]:
    """What is recorded from right now, one name for each recording."""
    of = {line.split("\t")[0]: line.split("\t")[1] for line in pactl(desk, "list", "short", "sources").splitlines()}
    return [of.get(line.split("\t")[1]) for line in pactl(desk, "list", "short", "source-outputs").splitlines()]


def test_it_follows_another_output(desk):
    viewer = desk.viewer(**SCREEN, audio=True)
    until(lambda: loud(viewer), 10, "the tone")
    for name in ("two", "one"):             # where the tone goes meanwhile is the sound server's choice
        choose(desk, name)
        until(lambda name=name: recorded(desk) == [f"{name}.monitor"], 12, f"the sound of {name}")
        count = len(viewer.sound)
        until(lambda count=count: len(viewer.sound) > count + 25, 8, "packets again")
    assert [one["on"] for one in viewer.reports] == [True]


def gone(desk, name):
    """The output is unplugged."""
    if SERVER == "pulseaudio":
        number = next(line.split()[0] for line in pactl(desk, "list", "short", "modules").splitlines()
                      if f"sink_name={name}" in line.split())
        pactl(desk, "unload-module", number)
    else:
        number = next(line.split("\t")[0] for line in pactl(desk, "list", "short", "sinks").splitlines()
                      if line.split("\t")[1] == name)
        subprocess.run(["pw-cli", "destroy", number], env=desk.env, check=True, capture_output=True, timeout=10)


@pytest.mark.parametrize("desk", [True], indirect=True)
def test_an_output_that_goes_never_leaves_him_at_the_microphone(desk):
    """A sound server moves the recording to the microphone when the output that was heard goes."""
    viewer = desk.viewer(**SCREEN, audio=True)
    until(lambda: loud(viewer), 10, "the tone")
    gone(desk, "one")
    until(lambda: recorded(desk) == ["two.monitor"], 8, "the other output")
    assert [one["on"] for one in viewer.reports] == [True] and not viewer.of("error")
    gone(desk, "two")                       # no output at all: he is told, and nothing is recorded
    assert viewer.wait("error")["code"] == "no_sound"
    until(lambda: recorded(desk) == [], 8, "the end of the recording")
    assert [one["on"] for one in viewer.reports] == [True, False]
    count = len(viewer.sound)
    viewer.send("keyframe")
    viewer.picture(2)
    assert len(viewer.sound) == count and viewer.process.poll() is None


def test_a_pause_is_silent_and_a_resume_is_not(desk):
    viewer = desk.viewer(**SCREEN, audio=True)
    until(lambda: loud(viewer), 10, "the tone")
    viewer.send("pause")
    until(lambda: [one["t"] for one in viewer.reports] == ["audio", "audio", "pause"])
    count = len(viewer.sound)
    viewer.send("audio", on=True)                                   # sound rests during a pause, also when asked
    time.sleep(0.5)
    assert len(viewer.sound) == count and len(viewer.reports) == 3
    viewer.send("resume")
    until(lambda: len(viewer.sound) > count + 25 and loud(viewer), 10, "the tone after the pause")


def test_sound_that_is_begun_anew_leaves_nothing_behind(desk):
    """Every start is a pipeline of its own. One that is handed to its own signals is never freed, with its files."""
    viewer = desk.viewer(**SCREEN, audio=True)
    until(lambda: loud(viewer), 10, "the tone")

    def again():
        heard = len(viewer.reports)
        viewer.send("audio", on=False)
        viewer.send("audio", on=True)
        until(lambda: [one["on"] for one in viewer.reports[heard:]] == [False, True], 8, "off and on")
        count = len(viewer.sound)
        until(lambda: len(viewer.sound) > count + 5, 8, "packets again")

    def open_files():
        time.sleep(1)                                               # a pipeline that has ended closes its files by itself
        return len(os.listdir(f"/proc/{viewer.process.pid}/fd"))

    again()                                                         # what is opened once and then kept
    before = open_files()
    for _ in range(8):
        again()
    assert open_files() <= before + 2, (before, open_files())


MISSING = """
import gi
gi.require_version("Gst", "1.0")
from gi.repository import GLib, Gst
from vpc.screen import sound
Gst.init(None)
tried = []
def missing(_):
    tried.append(sound.output())
    raise GLib.Error('no element "opusenc"')
Gst.parse_launch, sound.output = missing, lambda: "speakers.monitor"
said = []
one = sound.Sound(said.append, said.append, lambda: said.append("lost"))
print(one.start(), one.on, said)
sound.output = lambda: "microphone"             # whatever the sound server answers: never what is no output
print(one.start(), one.on, said, tried)
"""


@needs(PYTHON)
def test_a_pc_without_a_part_of_gstreamer_and_a_name_that_is_no_output():
    done = subprocess.run([PYTHON, "-c", MISSING], cwd=Path(__file__).resolve().parents[2], capture_output=True,
                          text=True, timeout=60)
    assert done.stdout.splitlines()[-2:] == ["False False []", "False False [] ['speakers.monitor']"], \
        done.stderr[-2000:]


def test_a_pc_without_a_sound_server():
    with Desktop(x11=XVFB, screen="640x480") as desk:
        viewer = desk.viewer(**SCREEN)
        viewer.picture()
        viewer.send("audio", on=True)
        assert viewer.wait("error")["code"] == "no_sound"
        assert not viewer.reports and viewer.process.poll() is None
