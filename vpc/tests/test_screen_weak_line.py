"""How picture and encoder follow the capture and the line to the viewer, on the clock of `test_screen_video.World`."""
import pytest
from test_screen_video import BUDGET, World


def narrow(w, kbit, trip):
    """The line takes so many bits a second, one picture after the other. Returns (when, how long it took) of each."""
    free, waits = [w.now], []

    def send(kind, key, seq, ms, data):
        free[0] = max(free[0], w.now) + len(data) / 125 / kbit
        waits.append((w.now, free[0] + trip - w.now))
        w.sent.append((w.now, key, seq, ms, len(data)))
        w.after(free[0] + trip - w.now, lambda: w.video.ack(seq))
    w.video._send = send
    return waits


def test_the_pace_of_the_capture_is_enough():
    """It keeps 30 a second itself, or a little more than that. Two clocks would add up their waits."""
    w, waits = World(took=0.001), []
    w.show("first")
    w.run(0.2)
    for number in range(120):
        shown, count = w.now, len(w.sent)
        w.show(f"{number}")
        w.run(0.032)
        waits.append(w.sent[count][0] - shown)
    assert max(waits) < 0.002


def test_a_key_frame_does_not_make_a_line_weak():
    """It is ten times as large as the others and takes 0.4 s here, on a line with twice the bits that he asked for."""
    w = World(size=lambda raw, key: 400_000 if key else BUDGET)
    narrow(w, 8000, 0.05)
    for _ in range(4):
        w.moving(3)
        assert w.video.flow.kbit == 4000
        w.video.key()


def test_whole_pictures_count_like_all_others():
    """Each JPEG is a key frame. They must not pile up on a weak line because of that."""
    w = World(trip=None, kbit=1000, size=lambda raw, key: 100_000)

    def stills(done, failed):
        encoder = w.good(done, failed)
        encoder.turns = False
        return encoder
    w.kinds = [stills]
    w.moving(3)
    assert len(w.sent) == 2


def test_bits_follow_the_line():
    w = World(trip=0.05, size=lambda raw, key: BUDGET / 2)
    w.moving(2)
    w.trip = 0.4
    w.moving(6)
    encoder = w.made[0]
    assert encoder.kbits and encoder.kbits[0] <= 2800 and w.video.flow.kbit < 2000


def test_an_encoder_that_pays_for_every_step_with_a_key_frame():
    """The graphics chip of mercy: small steps are left out, and a weak line gets the encoder chosen for weak lines."""
    w = World()

    def chip(done, failed):
        encoder = w.good(done, failed)
        encoder.smooth = False
        return encoder
    w.kinds = [chip]
    w.show("a")
    w.run(1)
    for kbit, made in ((3600, 1), (3100, 1), (2800, 2), (3700, 2), (4000, 3), (900, 4)):
        w.video.flow.kbit = float(kbit)
        w.video._bits()
        assert (len(w.made), w.made[-1].kbits) == (made, []), kbit
    w.video.ack(0)
    w.run(1)
    assert w.made[-1].pushed == [("a", True)]


def test_to_the_encoder_for_weak_lines_and_back():
    """Also from one that takes a new bit rate without a key frame: NVIDIA's leaves the text blurred on a weak line."""
    w = World(kbit=4000)
    w.show("a")
    w.run(1)
    for kbit, made in ((1100, 1), (900, 2), (500, 2), (1000, 2), (1400, 2), (1600, 3), (2000, 3)):
        w.video.flow.kbit = float(kbit)
        w.video._bits()
        assert len(w.made) == made, kbit


@pytest.mark.parametrize("trip", [0.05, 0.36])
def test_a_line_that_is_weak_from_the_start(trip):
    """700 kbit/s where 4000 were asked for. The key frame alone takes over a second; after a few seconds what he does
    has to show again soon."""
    w = World(trip=None, size=lambda raw, key: 100_000 if key else w.video.flow.kbit * 125 / 30)
    waits = narrow(w, 700, trip)
    w.moving(12)
    late = [wait for when, wait in waits if when > 106]
    assert max(late) < trip + 0.35 and len(late) / 6 > 15
    assert 300 <= w.video.flow.kbit <= 800


def test_a_very_long_line_is_not_a_weak_one():
    w = World(trip=0.8, size=lambda raw, key: BUDGET)
    for _ in range(10):
        w.moving(1)
        assert w.video.flow.kbit == 4000


def test_a_line_that_became_longer_for_good():
    """For a while that looks like a weak line. After half a minute it is known to be only a long one, and the picture
    gets better again step by step (15 % every 3 s)."""
    w = World(trip=0.05, size=lambda raw, key: BUDGET / 2)
    w.moving(5)
    w.trip = 0.4
    w.moving(20)
    assert w.video.flow.kbit < 2000
    w.moving(90)
    assert w.video.flow.trip == pytest.approx(0.4, abs=0.02) and w.video.flow.kbit == 4000


def test_back_to_the_socket_is_no_weak_line():
    """The direct path takes 10 ms, the way through the server 360: that is how long it is, not what piles up on it."""
    w = World(trip=0.01, size=lambda raw, key: BUDGET / 2)
    w.moving(4)
    w.trip = 0.36
    w.video.another_path()
    for _ in range(5):
        w.moving(1)
        assert w.video.flow.kbit == 4000


def test_another_path_starts_with_a_key_frame_and_says_what_comes():
    w = World(trip=0.36)
    w.moving(2)
    w.video.flow.kbit = 1200.0
    w.video._bits()
    w.trip = 0.01
    count = len(w.sent)
    w.video.another_path()
    w.run(0.1)
    assert w.sent[count][1] is True and len(w.videos()) == 2
    w.show("next")
    w.run(0.1)
    assert w.video.flow.trip == pytest.approx(0.01)
    assert w.made[0].kbits == [1200, 4000]                          # the old line was weak, not this one
