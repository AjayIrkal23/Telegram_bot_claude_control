"""How picture and encoder follow the line to the viewer, on the clock of `test_screen_video.World`."""
import pytest
from test_screen_video import BUDGET, World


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
    free, waits = [w.now], []

    def send(kind, key, seq, ms, data):
        free[0] = max(free[0], w.now) + len(data) / 125 / 700
        waits.append((w.now, free[0] + trip - w.now))
        w.sent.append((w.now, key, seq, ms, len(data)))
        w.after(free[0] + trip - w.now, lambda: w.video.ack(seq))
    w.video._send = send
    w.moving(12)
    late = [wait for when, wait in waits if when > 106]
    assert max(late) < trip + 0.35 and len(late) / 6 > 15
    assert 300 <= w.video.flow.kbit <= 800


def test_a_very_long_line_is_not_a_weak_one():
    w = World(trip=0.8, size=lambda raw, key: BUDGET)
    for _ in range(10):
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
