"""The first picture does not wait for NVIDIA's part of GStreamer, which loads for 2 to 10 s, and nothing else does."""
import json
import subprocess

import pytest
from test_screen_encoders import GIRNI, MERCY, SOFT
from test_screen_video import World
from test_screen_world import ALL, DATA, PYTHON, needs

from vpc.screen.recipes import now, recipes


def names(there, ready, idle=lambda: []):
    found = now(recipes(ALL, there, 4000, idle, lambda: True), lambda: ready)
    return list(dict.fromkeys(one.chain.split(" name=enc")[0].split()[-1] for one in found))


def test_another_encoder_begins_while_the_card_gets_ready():
    assert names(MERCY, True)[0] == "nvh264enc"
    assert names(MERCY, False) == ["vah264enc", "x264enc", "openh264enc", "vp8enc", "jpegenc", "nvh264enc"]
    assert names(GIRNI, False)[:2] == ["x264enc", "openh264enc"]
    assert names(["nvh264enc"], False) == ["nvh264enc"]                     # then he has to wait for it


def test_a_card_that_is_not_wanted_is_not_loaded():
    """Loading wakes it: on a laptop whose card sleeps, on a line that is too weak for it, and where there is none."""
    def asked():
        raise AssertionError("this begins to load it")
    for kbit, there, awake in ((4000, MERCY, False), (600, GIRNI, True), (4000, SOFT, True)):
        found = recipes(ALL, there, kbit, lambda: [], lambda awake=awake: awake)
        assert now(found, asked) == found
    assert now([], asked) == []


def test_the_change_to_the_better_encoder():
    w = World()
    w.show("a")
    w.run(1)
    count = len(w.sent)
    w.better()
    w.run(1)
    assert w.made[0].stopped and w.made[1].pushed == [("a", True)]          # also on a screen that stands still
    assert [key for _, key, *_ in w.sent[count:]] == [True] and len(w.made) == 2


@pytest.mark.parametrize("weak", [True, False])
def test_no_change_where_it_would_do_harm(weak):
    """On a line that has become weak the card would leave the text blurred; during a pause nothing is sent."""
    w = World()
    w.show("a")
    w.run(1)
    if weak:
        w.video.flow.kbit = 500.0
        w.video._bits()
    else:
        w.video.pause()
    made, count = len(w.made), len(w.sent)
    w.better()
    w.run(1)
    assert len(w.made) == made and (weak or len(w.sent) == count)


@needs(PYTHON)
def test_the_first_picture_on_this_pc():
    """With the real card: pictures come and the main loop, on which every key is let go, never stands still. Also while
    other programs wake the cards: then opening an encoder and nvidia-smi take 1.5 s here (`first.py`), once 3.8. And when
    a card refuses one more encoder, the next is tried."""
    done = subprocess.run([PYTHON, "-I", str(DATA / "first.py")], capture_output=True, text=True, timeout=110)
    if "no card" in done.stdout:
        pytest.skip("not here: an NVIDIA card that is awake")
    said = json.loads(done.stdout.splitlines()[-1])
    assert said["wrong"] == [], said
    assert said["stood"] < 1 and said["first"] < said["ready"], (said, done.stderr[-2000:])
    assert said["encoders"][0] == "x264enc" and said["encoders"][-1].startswith("nvh264"), said
    assert said["keys"] == [True, True] and said["again"] < 0.5, said       # one for each encoder; then at once the card
