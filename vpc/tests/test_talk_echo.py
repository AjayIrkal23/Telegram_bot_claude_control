"""His voice out of the microphone of the PC (SPEC talk 5.6, 5.8), in a calculated room: what the loudspeaker plays
comes back late and weaker, and the people in the room speak into the same microphone. No `gi`, no sound server."""
import array
import ctypes
import math
import random

import pytest

from vpc.talk import echo
from vpc.tests.data.talk.room_speech import HIS, RATE, ROOM, clip, db, rms, timeline

FRAME = 320
TAPS = ((368, 1.0), (592, 0.45), (976, 0.25), (1552, 0.12))         # 23 ms and three walls, of the echo's strength


def run(him_at, room_at, gain=0.4, taps=TAPS, room_level=3000.0, seconds=20, loudspeaker=None, lost=0):
    """-> (what the microphone heard, the room's voice alone, what goes out), sample for sample. `lost`: so many samples
    of the microphone never came, at second 8."""
    him, voice = timeline(HIS, 3000, seconds, him_at), timeline(ROOM, room_level, seconds, room_at)
    sound = array.array("h", (clip(loudspeaker(one)) for one in him)) if loudspeaker else him
    noise = random.Random(7)
    mic = array.array("h", (clip(voice[at] + noise.gauss(0, 8)
                                 + gain * sum(part * sound[at - late] for late, part in taps if at >= late))
                            for at in range(len(him))))
    del mic[8 * RATE:8 * RATE + lost]
    out, canceller = array.array("h"), echo.Echo()
    for at in range(0, len(mic) - FRAME + 1, FRAME):
        out.frombytes(canceller.clean(mic[at:at + FRAME].tobytes(), him[at:at + FRAME].tobytes()))
    canceller.close()
    return mic, voice, out


def span(samples, start, end):
    return samples[round(start * RATE):round(end * RATE)]


@pytest.mark.parametrize("gain,taps", [(0.4, TAPS), (0.4, TAPS[:1]), (1.0, TAPS), (0.1, TAPS[:1])])
def test_him_alone_then_both_then_the_room_alone(gain, taps):
    mic, voice, out = run([(0, 14)], [(8, 20)], gain, taps)
    echo_db = db(span(out, 4, 8), span(mic, 4, 8))
    both_db, room_db = db(span(out, 8, 14), span(voice, 8, 14)), db(span(out, 14, 20), span(voice, 14, 20))
    print(f"echo {echo_db:.0f} dB, both {both_db:+.1f} dB, room alone {room_db:+.1f} dB")
    assert echo_db <= -25 and both_db >= -8 and room_db >= -3


def test_the_echo_of_a_loudspeaker_that_distorts_is_held_back():
    """No canceller takes distortion away (-11 dB by itself here); the hold-back does the rest."""
    mic, voice, out = run([(0, 14)], [(8, 20)], taps=TAPS[:1], loudspeaker=lambda one: 15000 * math.tanh(one / 15000))
    echo_db, both_db = db(span(out, 4, 8), span(mic, 4, 8)), db(span(out, 8, 14), span(voice, 8, 14))
    print(f"echo {echo_db:.0f} dB, both {both_db:+.1f} dB")
    assert echo_db <= -25 and both_db >= -8


def test_the_echo_of_a_pulsed_tone_stays_held():
    """No canceller learns a room from one pure tone: it leaves much of each pulse, and the level control raises that in
    the pauses. The limit of 25 dB is for his voice; what is sure for a tone are the 20 dB of the hold-back."""
    pulse = [clip(8500 * min(1, at / 160, (3200 - at) / 160) * math.sin(2 * math.pi * 880 * at / RATE))
             for at in range(3200)]
    him = array.array("h", (pulse + [0] * 6400) * 22)
    mic, canceller = array.array("h", bytes(2 * 1085)) + him[:-1085], echo.Echo()
    out = array.array("h", b"".join(canceller.clean(mic[at:at + FRAME].tobytes(), him[at:at + FRAME].tobytes())
                                    for at in range(0, len(him), FRAME)))
    canceller.close()
    echo_db = db(span(out, 4, 13), span(mic, 4, 13))
    print(f"echo {echo_db:.0f} dB")
    assert echo_db <= -20


def test_a_lost_piece_of_the_microphone_s_sound_does_not_let_the_echo_through():
    """6 ms that never came move the echo off what the canceller learned: until it has learned anew, only the hold-back
    is there."""
    mic, _, out = run([(0, 14)], [], taps=TAPS[:1], seconds=14, lost=100)
    learning_db, learned_db = db(span(out, 8, 10), span(mic, 8, 10)), db(span(out, 10, 13), span(mic, 10, 13))
    print(f"echo {learning_db:.0f} dB while it learns, then {learned_db:.0f} dB")
    assert learning_db <= -10 and learned_db <= -25


def test_both_from_the_first_second():
    mic, voice, out = run([(0, 20)], [(0, 10)])
    both_db, echo_db = db(span(out, 0, 10), span(voice, 0, 10)), db(span(out, 11, 20), span(mic, 11, 20))
    print(f"both {both_db:+.1f} dB, afterwards echo {echo_db:.0f} dB")
    assert both_db >= -8 and echo_db <= -25


def test_a_headset_and_a_room_12_db_quieter_than_he_is():
    _, voice, out = run([(0, 14)], [(8, 20)], gain=0, room_level=750)
    both_db, room_db = db(span(out, 8, 14), span(voice, 8, 14)), db(span(out, 14, 20), span(voice, 14, 20))
    print(f"both {both_db:+.1f} dB, room alone {room_db:+.1f} dB")
    assert both_db >= -8 and room_db >= -3
    assert rms(span(out, 1, 8)) < 100                   # nothing of him comes from anywhere


def test_a_microphone_of_zeros_breaks_nothing():
    canceller, played = echo.Echo(), timeline(HIS, 3000, 2, [(0, 2)]).tobytes()
    for at in range(0, len(played), 640):
        assert canceller.clean(bytes(640), played[at:at + 640]) == bytes(640)
    voice = timeline(ROOM, 3000, 2, [(0, 2)]).tobytes()
    out = b"".join(canceller.clean(voice[at:at + 640], bytes(640)) for at in range(0, len(voice), 640))
    assert rms(array.array("h", out)) > 1000
    canceller.close()
    canceller.close()
    assert canceller.clean(voice[:640], bytes(640)) == bytes(640)     # closed: silence, never a crash


def steady(level: int) -> array.array:
    return array.array("h", [level, -level] * 160)


def held(mic: int, cleaned: int, played: int = 3000, frames: int = 60) -> list[int]:
    """The level of each frame that leaves the hold-back when every frame before it was the same."""
    rule = echo.HoldBack()
    return [round(rms(rule(steady(mic), steady(played), steady(cleaned)))) for _ in range(frames)]


def test_what_is_left_of_an_echo_is_held_back_step_by_step():
    levels = held(mic=1200, cleaned=300)                # an echo of 0.4, a rest far below half of what is played
    assert levels[0] == 219 and levels[-1] == 30        # 0.3 of the way down with each frame, to a tenth


def test_a_voice_louder_than_the_echo_can_be_is_not_held():
    assert set(held(mic=2700, cleaned=1600)) == {1600}


def test_one_loud_frame_alone_does_not_open_the_hold_back():
    rule = echo.HoldBack()

    def left(cleaned: int, mic: int = 1200) -> int:
        return round(rms(rule(steady(mic), steady(3000), steady(cleaned))))

    for _ in range(60):
        left(300)
    assert left(2000) == 200            # where a tone sets in the canceller leaves most of it: still a tenth
    assert left(300) == 30
    assert left(2000, mic=2400) == 200
    assert left(2000, mic=2400) == 1100     # the second in a row is a voice: half of the way up


def test_more_than_the_microphone_heard_is_no_voice():
    rule = echo.HoldBack()

    def left(cleaned: int, mic: int = 1200) -> int:
        return round(rms(rule(steady(mic), steady(3000), steady(cleaned))))

    for _ in range(60):
        left(2000)
    assert left(2000) == 200                # the canceller lost the echo: a voice would be louder at the microphone
    assert {left(1500) for _ in range(14)} == {150}     # nor is what is left in the 280 ms after it, however loud
    assert left(1500) == 825                # from then on it counts as a voice again: half of the way up
    left(2000)
    assert left(2000, mic=2700) < left(2000, mic=2700) < left(2000, mic=2700)       # a real voice opens it at once


def test_after_lost_sound_what_is_left_of_the_echo_proves_no_voice_for_two_seconds():
    """Seen once on a busy PC: 48 ms were missing, the canceller gave out as much as the microphone heard and no more,
    and a syllable of his went back to him at its full strength."""
    rule = echo.HoldBack()

    def left(cleaned: int, mic: int = 1200) -> int:
        return round(rms(rule(steady(mic), steady(3000), steady(cleaned))))

    for _ in range(60):
        left(300)
    rule.lost()
    assert left(2000) == 200                            # more than the microphone heard does not make it shorter
    assert {left(1500) for _ in range(99)} == {150}
    assert left(1500) == 825
    rule.lost()
    assert left(2000, mic=2700) < left(2000, mic=2700)  # a voice louder than the echo can be is heard all the same


def test_without_an_echo_nothing_is_held_for_long():
    levels = held(mic=10, cleaned=300)                  # a headset: the microphone hears nothing of what is played
    assert levels[12] < 40 and 160 < levels[13] < 170 and levels[-1] == 300  # found out after 280 ms, half way up


def test_nothing_is_held_while_he_says_nothing():
    assert set(held(mic=1200, cleaned=300, played=150)) == {300}


@pytest.mark.parametrize("mic,played", [(bytes(638), bytes(640)), (bytes(640), bytes(960)), (b"", b"")])
def test_a_frame_of_another_length_never_reaches_the_library(mic, played):
    canceller = echo.Echo()
    with pytest.raises(ValueError):
        canceller.clean(mic, played)
    canceller.close()


def test_available_says_whether_the_library_is_there(monkeypatch):
    assert echo.available()

    def missing(name):
        raise OSError(name)
    monkeypatch.setattr(ctypes, "CDLL", missing)
    assert not echo.available()
