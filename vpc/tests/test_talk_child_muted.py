"""A mute that the sound server keeps for the child's streams (SPEC talk 5.4). Ubuntu loads `module-stream-restore`,
which puts it on the next stream of the same program: no tone would be heard and the microphone would open all the same.
What is heard and what is muted is read from the private sound server, never from the child."""
# ruff: noqa: F811  (the world's fixtures, imported and then asked for by name)
import time

import pulsectl
import pytest
from test_screen_world import until
from test_talk_world import NEEDS, OURS, child, opened, room, services  # noqa: F401

from vpc.talk.wire import pack

pytestmark = NEEDS


@pytest.fixture
def mixer(room):
    """What somebody at the PC mutes in."""
    with pulsectl.Pulse("test-mixer", server=room.env["PULSE_SERVER"]) as pulse:
        yield pulse


@pytest.fixture
def kept(room):
    """A sound server that keeps what was muted, as Ubuntu's does."""
    module = room.pactl("load-module", "module-stream-restore").strip()
    yield
    room.pactl("unload-module", module)


def ours(listed: list) -> list:
    return [one for one in listed if one.proplist.get("application.name") == OURS]


def say(one, room, packets: slice) -> None:
    """His voice, as the app sends it."""
    for number, packet in enumerate(room.packets()[packets], packets.start + 1):
        one.write(2, pack(number, [packet]))


def test_a_kept_mute_silences_neither_the_tone_nor_his_voice_nor_the_room(room, services, child, mixer, kept):
    first = child()
    opened(first, room)
    say(first, room, slice(0, 50))
    until(lambda: ours(mixer.sink_input_list()), what="the stream of his voice")
    for stream in [*ours(mixer.sink_input_list()), *ours(mixer.source_output_list())]:
        mixer.mute(stream, True)
    first.app("end")
    assert first.closed() == "ended"
    time.sleep(1)
    began = time.monotonic()
    second = child()
    opened(second, room)
    tone = room.ear.since(began)
    assert tone and 0.7 <= tone[-1] - tone[0] <= 1.3, "the tone was not heard"
    until(lambda: [one.mute for one in ours(mixer.source_output_list())] == [0], 2, "a recording that is not muted")
    since = time.monotonic()
    say(second, room, slice(0, 50))
    until(lambda: room.ear.since(since), 5, "his voice in the room")


def test_muted_while_it_rings_the_tone_counts_for_nothing(room, services, child, mixer):
    began = time.monotonic()
    one = child()
    until(lambda: room.ear.since(began), what="the tone")
    for stream in ours(mixer.sink_input_list()):
        mixer.mute(stream, True)
    assert one.closed() == "no_tone" and not room.recordings.seen(began)
