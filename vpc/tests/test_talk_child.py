"""The phases of a conversation and its ends (SPEC talk 5.5), with the real child. The times are those of the plan, so
the tests of 30 and 60 seconds take as long."""
# ruff: noqa: F811  (the world's fixtures, imported and then asked for by name)
import subprocess
import time

import pytest
from test_screen_world import PYTHON, until
from test_talk_world import CHILD, NEEDS, child, opened, room, services  # noqa: F401

from vpc.talk.wire import pack

pytestmark = NEEDS


def test_parts_says_whether_this_pc_can_talk(room):
    def parts(*program) -> str:
        return subprocess.run([PYTHON, "-I", "-B", *program, "--parts"], env=room.env, capture_output=True, text=True,
                              timeout=60).stdout.strip()
    without = (f"import sys\nsys.path.insert(0, {str(CHILD.parents[2])!r})\nfrom vpc.talk import chain, main\n"
               "chain.PARTS += ('no-such-part',)\nmain.main()")
    assert parts(str(CHILD)) == "yes" and parts("-c", without) == "no"


def test_three_seconds_of_silence_close_the_microphone_and_the_next_message_rings_again(room, services, child):
    one = child()
    opened(one, room)
    tones = len(one.tones())
    one.alive, at = False, time.monotonic()
    one.until_state(5, phase="waiting")
    room.recordings.ended(at, 4)
    assert time.monotonic() - at >= 2.3
    until(lambda: services.body() == "The line is interrupted. The microphone is off.")
    since = time.monotonic()
    one.alive = True
    opened(one, room)
    assert len(one.tones()) == tones + 1
    assert room.recordings.first(since) >= room.ear.since(since)[-1] - 0.05


def test_voice_alone_is_a_sign_of_life_and_thirty_seconds_without_one_end_the_line(room, services, child):
    one = child()
    opened(one, room)
    one.alive = False
    for number, packet in enumerate(room.packets()[:8], 1):
        one.write(2, pack(number, [packet]))
        time.sleep(0.6)
    assert one.state()["phase"] == "open" and room.recordings.now() == 1
    at = time.monotonic()
    assert one.closed(35) == "lost" and 28 <= time.monotonic() - at <= 31


def test_pause_closes_resume_rings_again_and_a_minute_ends_it(room, services, child):
    one = child()
    opened(one, room)
    at = one.app("pause")
    room.recordings.ended(at)
    one.until_state(3, phase="paused")
    until(lambda: services.body() == "The line is interrupted. The microphone is off.")
    sent = len(one.voice)
    time.sleep(1.5)                                             # signs of life go on: they open no paused line
    assert one.state()["phase"] == "paused" and len(one.voice) == sent and not room.recordings.now()
    tones = len(one.tones())
    one.app("resume")
    opened(one, room)
    assert len(one.tones()) == tones + 1
    one.alive = False
    at = one.app("pause")
    assert one.closed(65) == "paused" and 59 <= time.monotonic() - at <= 62


def test_a_pause_during_the_tone_opens_nothing(room, services, child):
    began = time.monotonic()
    one = child()
    until(lambda: room.ear.since(began), what="the tone")
    one.app("pause")
    one.until_state(3, phase="paused")
    time.sleep(2)
    assert one.state()["phase"] == "paused" and not room.recordings.seen(began)


def test_an_answer_of_the_agent_that_comes_after_the_pause_rings_nothing(room, services, child):
    one = child(answers=False)
    until(one.tones)
    one.app("pause")
    one.until_state(3, phase="paused")
    since = one.agent("tone")
    time.sleep(5.5)                                     # and the 5 s of the tone that was given up count no more
    assert not room.ear.since(since) and not room.recordings.seen(since) and not one.of("closed")


def test_silence_before_the_tone_leads_to_waiting_not_to_no_tone(room, services, child):
    one = child(answers=False, alive=False)
    one.until_state(5, phase="waiting")
    time.sleep(2.5)
    assert not one.of("closed")


def test_heard_counts_during_the_tone_and_his_voice_is_played_only_when_open(room, services, child):
    one = child(answers=False)
    until(one.tones)
    since, packets = time.monotonic(), room.packets()
    for number, packet in enumerate(packets[:50], 1):
        one.write(2, pack(number, [packet]))
    until(lambda: any(heard["seq"] == 50 for heard in one.of("heard")), what="heard up to 50")
    time.sleep(0.5)
    assert one.state()["phase"] == "ringing" and not room.ear.since(since)
    one.agent("tone")
    opened(one, room)
    time.sleep(0.5)                                             # the tail of the tone
    since = time.monotonic()
    for number, packet in enumerate(packets[50:], 51):
        one.write(2, pack(number, [packet]))
        time.sleep(0.02)
    until(lambda: room.ear.since(since), what="his voice in the room")


def test_the_room_reaches_him_and_the_state_is_told(room, services, child):
    one = child()
    opened(one, room)
    until(lambda: len(one.voice) > 20, what="packets of the room")
    state = one.state()
    assert set(state) - {"at"} == {"t", "phase", "room", "weak", "since"} and state["weak"] is False
    assert one.of("heard")[0].keys() >= {"seq", "lost", "via"}


def test_a_line_that_is_weak_says_so(room, services, child):
    one = child(alive=False)
    one.app("heard", seq=0, lost=0, via="relay")
    opened(one, room)
    for _ in range(8):
        one.app("heard", seq=0, lost=40, via="relay")
        time.sleep(0.5)
    assert one.state()["weak"] is True


def test_a_flood_of_his_voice_is_played_only_in_part_and_counted_as_heard(room, services, child, tmp_path):
    played = tmp_path / "played"
    one = child(patch=f"from vpc.talk import chain\n"
                      f"chain.Chain.play = lambda *_: open({str(played)!r}, 'a').write('.')")
    opened(one, room)
    packet, began = room.packets()[0], time.monotonic()
    for first in range(1, 2001, 5):
        one.write(2, pack(first, [packet] * 5))
    until(lambda: any(heard["seq"] == 2000 for heard in one.of("heard")), what="heard up to 2000")
    assert 250 <= len(played.read_text()) <= 250 + 100 * (time.monotonic() - began)


# Sleep from the moment that the file is there: the clock that counts it is ahead then, `time.monotonic` is not
SLEPT = """
import os, time
awake = time.clock_gettime
time.clock_gettime = lambda which: awake(which) + {} * (which == time.CLOCK_BOOTTIME and os.path.exists({!r}))
"""


@pytest.mark.parametrize("what,seconds,reason", [("silent", 60, "lost"), ("paused", 60, "paused"),
                                                 ("no notice", 20, "no_notice")])
def test_the_times_go_on_while_the_pc_sleeps(room, services, child, tmp_path, what, seconds, reason):
    slept = tmp_path / "slept"
    one = child(patch=SLEPT.format(seconds, str(slept)))
    opened(one, room)
    one.alive = False
    if what == "paused":
        one.app("pause")
        one.until_state(3, phase="paused")
    if what == "no notice":
        services.order("drop", name="shell")
        one.until_state(3, phase="ringing")
    time.sleep(0.6)                                             # what was on its way has arrived
    slept.touch()
    assert one.closed(2.5) == reason


def test_a_lost_notice_is_tried_once_a_second_also_after_sleep(room, services, child, tmp_path):
    slept = tmp_path / "slept"
    slept.touch()                                               # the two clocks are 60 s apart from the start
    one = child(patch=SLEPT.format(60, str(slept)))
    opened(one, room)
    services.order("refuse", on=True)
    count = len(services.notices())
    services.order("shut", id=services.notices()[-1]["id"])
    time.sleep(2.2)
    assert 1 <= len(services.notices()) - count <= 4


@pytest.mark.parametrize("which", ["mic", "speaker"])
def test_a_device_that_the_sound_server_does_not_know_ends_with_device(room, services, child, which):
    began = time.monotonic()
    one = child(**{which: "nobody"})
    assert one.closed() == "device" and not room.recordings.seen(began)


def test_a_microphone_that_goes_ends_the_line(room, services, child):
    one = child()
    opened(one, room)
    at = time.monotonic()
    room.unplug()
    try:
        assert one.closed() == "device"
        room.recordings.ended(at, 4)
    finally:
        room.microphone()


def test_end_of_the_app_ends_it(room, services, child):
    one = child()
    opened(one, room)
    at = one.app("end")
    assert one.closed() == "ended"
    room.recordings.ended(at)
    assert services.log.lines(call="Uninhibit", args=[7]) and services.taken_away()
