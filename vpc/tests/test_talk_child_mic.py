"""The rules for the PC's microphone (SPEC talk 5.4), with the real child on a private sound server: every claim about
the microphone is read from that server's list of recordings, never from what the child says about itself."""
# ruff: noqa: F811  (the world's fixtures, imported and then asked for by name)
import signal
import time

import pytest
from test_screen_world import until
from test_talk_world import NEEDS, Services, child, opened, room, services  # noqa: F401

pytestmark = NEEDS


def test_nothing_records_before_the_notice_is_answered_and_the_tone_has_ended(room, services, child):
    services.order("hold", on=True)
    began = time.monotonic()
    one = child()
    until(services.notices, what="the notice")
    time.sleep(1.5)
    assert not one.tones() and not room.ear.since(began) and not room.recordings.seen(began)
    services.order("hold", on=False)
    state = one.until_state(phase="open", room="on")
    opened(one, room)
    tone = room.ear.since(began)
    assert 0.7 <= tone[-1] - tone[0] <= 1.3                         # about a second, heard in the room
    assert room.recordings.first(began) >= tone[-1] - 0.05          # and only then the microphone
    assert abs(state["since"] - time.time()) < 15


def test_without_the_agents_answer_there_is_no_tone_and_no_recording(room, services, child):
    began = time.monotonic()
    one = child(answers=False)
    assert one.closed(9) == "no_tone"
    assert time.monotonic() - began >= 4.5
    assert one.tones() and not room.ear.since(began) and not room.recordings.seen(began)


def test_a_tone_that_does_not_end_keeps_the_microphone_closed(room, services, child):
    room.pactl("suspend-sink", "speaker", "1")
    try:
        began = time.monotonic()
        one = child()
        assert one.closed(10) == "no_tone" and not room.recordings.seen(began)
    finally:
        room.pactl("suspend-sink", "speaker", "0")


@pytest.mark.parametrize("how", ["no service", "refused"])
def test_without_a_notice_nothing_opens(room, child, how):
    services = Services(room, "session", "saver", *(["notes", "orders"] if how == "refused" else []))
    try:
        if how == "refused":
            services.order("refuse", on=True)
        began = time.monotonic()
        one = child()
        assert one.closed() == "no_notice"
        assert not one.tones() and not room.recordings.seen(began) and not room.ear.since(began)
    finally:
        services.log.end()


def test_the_buttons_of_the_notice_and_what_the_agent_learns(room, services, child):
    one = child()
    opened(one, room)
    tones = len(one.tones())
    at = services.press("mute")
    room.recordings.ended(at)
    one.until_state(3, room="muted")
    assert one.muted() == [True]
    until(lambda: "unmute" in services.actions())
    assert services.body() == "The microphone is off. Ajay cannot hear this room."
    since = services.press("unmute")
    opened(one, room)
    assert one.muted() == [True, False]
    # the button can be pressed from afar, through the live screen: the room hears every opening
    assert len(one.tones()) == tones + 1
    assert room.recordings.first(since) >= room.ear.since(since)[-1] - 0.05
    at = services.press("end")
    assert one.closed() == "ended_here"
    room.recordings.ended(at)
    assert one.muted() == [True, False, True] and one.reports[-1]["at"] <= one.of("closed")[0]["at"]
    assert services.taken_away()


def test_a_line_that_starts_muted_rings_and_records_nothing_until_switched_on(room, services, child):
    began = time.monotonic()
    one = child(muted=True)
    one.until_state(phase="open", room="muted")
    assert room.ear.since(began) and "unmute" in services.actions()
    time.sleep(1)
    assert not room.recordings.seen(began) and not one.muted()
    services.press("unmute")
    opened(one, room)
    assert len(one.tones()) == 2


def test_muted_in_the_settings_and_switched_off_here(room, services, child):
    one = child()
    opened(one, room)
    at = one.agent("mic", muted=True)
    one.until_state(3, room="mic_off")
    room.recordings.ended(at)
    until(lambda: "muted in the settings of this PC" in services.body())
    services.press("mute")
    one.until_state(3, room="muted")                                # two at once: the first of them
    services.press("unmute")
    one.until_state(3, room="mic_off")
    time.sleep(0.5)
    assert not room.recordings.now()
    tones, since = len(one.tones()), time.monotonic()
    one.agent("mic", muted=False)
    opened(one, room)
    assert len(one.tones()) == tones + 1                            # a new opening: the tone rings again
    assert room.recordings.first(since) >= room.ear.since(since)[-1] - 0.05


def test_on_a_locked_pc_that_shows_no_notices_the_microphone_stays_closed(room, services, child):
    room.hide(True)
    services.log.signal(signal.SIGUSR1)
    began = time.monotonic()
    one = child()
    one.until_state(phase="open", room="unseen")
    one.agent("mic", muted=True)
    time.sleep(1)
    assert one.state()["room"] == "unseen" and not room.recordings.seen(began)      # before every other cause
    one.agent("mic", muted=False)
    tones = len(one.tones())
    services.log.signal(signal.SIGUSR2)
    opened(one, room)
    assert len(one.tones()) == tones + 1
    at = time.monotonic()
    services.log.signal(signal.SIGUSR1)
    room.recordings.ended(at)
    one.until_state(3, room="unseen")


def test_a_lock_that_shows_notices_changes_nothing_and_sends_the_notice_again(room, services, child):
    one = child()
    opened(one, room)
    for number in (signal.SIGUSR1, signal.SIGUSR2):                 # at each lock and unlock
        count, at = len(services.notices()), time.monotonic()
        services.log.signal(number)
        until(lambda: len(services.notices()) > count, 3, "the notice again")
        time.sleep(0.5)
        assert one.state()["room"] == "on" and room.recordings.now() == 1 and room.recordings.changes[-1][0] < at


@pytest.mark.parametrize("how", [signal.SIGTERM, signal.SIGKILL, None], ids=["SIGTERM", "SIGKILL", "end of input"])
def test_no_recording_is_left_however_it_ends(room, services, child, how):
    one = child()
    opened(one, room)
    assert services.calls("Inhibit")[-1]["args"][2] == "Somebody talks with this room"
    assert not services.calls("Uninhibit")
    at = time.monotonic()
    if how is None:
        one.process.stdin.close()
    else:
        one.process.send_signal(how)
    assert one.process.wait(3) == (-how if how == signal.SIGKILL else 0)
    room.recordings.ended(at)
    if how != signal.SIGKILL:
        assert services.taken_away() and services.log.lines(call="Uninhibit", args=[7])
    assert not one.of("closed")                                     # the agent ended it: what the app hears is its
