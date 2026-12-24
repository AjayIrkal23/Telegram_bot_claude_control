"""Which pictures go to the encoder and out: the newest raw one, never a gap between encoded ones, sharper while the
screen stands still, the next encoder when one fails. With a clock of its own and an encoder that writes down."""
import heapq
import itertools
from types import SimpleNamespace

import pytest

from vpc.screen.video import Video

BUDGET = 4000 * 125 / 30                        # bytes of one picture at 4000 kbit/s and 30 a second


class World:
    def __init__(self, trip=0.05, encoders=None, took=0.01, size=lambda raw, key: 500, **config):
        self.now, self._todo, self._count = 100.0, [], itertools.count()
        self.trip, self.took, self.size = trip, took, size
        self.sent, self.said, self.made, self.ended = [], [], [], []
        self.config = {"codecs": ["avc1.42C028"], "maxw": 1920, "fps": 30, "kbit": 4000,
                       "about": {"monitor": "DP-4", "cursor": "frame"}} | config
        self.kinds = encoders or [self.good]
        self.video = Video(self.encoders, self.after, lambda: self.now, self.send, self.said.append, self.config,
                           self.ended.append)

    def after(self, seconds, what):
        heapq.heappush(self._todo, (self.now + seconds, next(self._count), what))

    def run(self, seconds):
        end = self.now + seconds
        while self._todo and self._todo[0][0] <= end:
            self.now, _, what = heapq.heappop(self._todo)
            what()
        self.now = end

    def encoders(self, codecs, raw, maxw, fps, kbit):
        self.asked = (codecs, raw.size, maxw, fps, kbit)
        return list(self.kinds)

    def good(self, done, failed):
        encoder = SimpleNamespace(size=(640, 360), fps=self.asked[3], kbit=self.asked[4], turns=True, smooth=True,
                                  pushed=[], stopped=False, kbits=[], done=done, failed=failed)

        def push(raw, key):
            encoder.pushed.append((raw.name, key))
            self.after(self.took, lambda: done(key, "avc1.42C028" if key else None, b"x" * int(self.size(raw, key))))
        def rate(kbit):
            encoder.kbit = kbit
            encoder.kbits.append(kbit)
        encoder.push, encoder.rate = push, rate
        encoder.stop = lambda: setattr(encoder, "stopped", True)
        self.made.append(encoder)
        return encoder

    def silent(self, done, failed):
        encoder = self.good(done, failed)
        encoder.push = lambda raw, key: encoder.pushed.append((raw.name, key))
        return encoder

    def missing(self, done, failed):
        raise RuntimeError("no element")

    def send(self, kind, key, seq, ms, data):
        self.sent.append((round(self.now, 4), key, seq, ms, len(data)))
        if self.trip is not None:
            self.after(self.trip, lambda: self.video.ack(seq))

    def show(self, name, size=(1920, 1080)):
        self.video.picture(SimpleNamespace(name=name, size=size))

    def moving(self, seconds, fps=60):
        """The screen changes all the time."""
        for number in range(int(seconds * fps)):
            self.show(f"{self.now:.2f}/{number}")
            self.run(1 / fps)

    def videos(self):
        return [one for one in self.said if one["t"] == "video"]


def test_the_first_picture_and_what_the_app_hears():
    w = World()
    w.show("a")
    w.run(0.2)
    assert w.made[0].pushed == [("a", True)]
    assert w.sent == [(100.01, True, 1, 10, 500)]
    assert w.said == [{"t": "video", "codec": "avc1.42C028", "w": 640, "h": 360, "monitor": "DP-4", "cursor": "frame"}]
    assert w.asked == (["avc1.42C028"], (1920, 1080), 1920, 30, 4000)


def test_a_change_goes_out_at_once_after_a_rest():
    w = World()
    w.show("a")
    w.run(5)
    w.show("b")
    w.run(0.0101)
    assert w.sent[-1][0] == pytest.approx(105.01)


@pytest.mark.parametrize("trip,least", [(0.01, 28), (0.36, 28)])
def test_thirty_pictures_a_second_also_on_a_long_line(trip, least):
    w = World(trip=trip)
    w.moving(6)
    later = [when for when, *_ in w.sent if when >= 102]
    assert least <= len(later) / 4 <= 38
    assert [seq for _, _, seq, *_ in w.sent] == list(range(1, len(w.sent) + 1))


def test_behind_drops_raw_pictures_never_encoded_ones():
    w = World(trip=None)
    w.moving(2)
    encoder, = w.made
    assert len(encoder.pushed) == len(w.sent) == 4                  # as much as may be on its way before an answer
    w.show("the last")
    w.run(1)
    assert len(w.sent) == 4
    w.video.ack(4)
    w.run(0.2)
    assert encoder.pushed[4] == ("the last", False)                 # the newest one, and nothing in between
    assert len(encoder.pushed) == len(w.sent) == 5
    w.run(20)
    assert len(w.sent) == 5 and w.video.flow.full is False


def test_a_key_frame_of_a_screen_that_stands_still():
    w = World()
    w.show("a")
    w.run(10)
    w.video.key()
    w.run(0.0101)
    assert w.made[0].pushed == [("a", True), ("a", True)] and w.sent[-1][0] == pytest.approx(110.01)


def test_a_key_frame_for_an_app_that_threw_everything_away():
    w = World(trip=None)
    w.moving(1)
    assert w.video.flow.full
    w.video.key()
    w.run(0.1)
    assert w.made[0].pushed[-1][1] is True


def test_a_fresh_decoder_gets_the_key_frame_first():
    """A picture is in the encoder when the app asks: it builds on ones that the app no longer has."""
    w = World()
    w.show("a")
    w.run(1)
    w.show("b")
    w.run(0.005)
    w.video.key()
    count = len(w.sent)
    w.run(1)
    assert w.made[0].pushed == [("a", True), ("b", False), ("b", True)]
    assert [(key, seq) for _, key, seq, *_ in w.sent[count:]] == [(True, 2)]


def test_a_large_change_is_sharpened_until_nothing_changes():
    sizes = {"small": 400, "large": BUDGET}
    left = [BUDGET, 0, BUDGET, BUDGET * 0.5, 0, 0, 0, 0, 0, 0]
    seen = []

    def size(raw, key):
        seen.append(raw.name)
        return sizes[raw.name] if seen.count(raw.name) == 1 else left.pop(0)
    w = World(size=size)
    w.show("small")
    w.run(3)
    assert seen == ["small"]                                        # a line of text was good at once
    w.show("large")
    w.run(3)
    assert seen == ["small"] + ["large"] * 9 and len(left) == 2     # four times nothing: enough
    gaps = [b[0] - a[0] for a, b in itertools.pairwise(w.sent[1:])]
    assert gaps[0] == pytest.approx(0.1)                            # first it has to stand still
    assert all(gap == pytest.approx(1 / 30, abs=0.002) for gap in gaps[1:])
    w.run(60)
    assert len(seen) == 10                                          # a still screen sends nothing at all


def test_sharpening_ends_and_does_not_hold_up_a_change():
    w = World(size=lambda raw, key: BUDGET)
    w.show("a")
    w.run(0.5)
    w.show("b")
    w.run(0.021)
    assert ("b", False) in w.made[0].pushed                         # it does not wait for its turn after "a"
    w.run(30)
    assert [name for name, _ in w.made[0].pushed].count("b") == 46


def test_an_encoder_that_fails():
    w = World()
    w.kinds = [w.missing, w.good, w.good]
    w.show("a")
    w.run(1)
    first, = w.made
    first.failed("the card went away")
    w.run(1)
    assert first.stopped and w.made[1].pushed == [("a", True)]
    first.done(True, "avc1.000000", b"late")                        # an old encoder that still says something
    assert len(w.sent) == 2 and not w.ended
    w.made[1].failed("this one too")
    assert w.ended == ["stopped"] and w.said[-1]["code"] == "not_supported"


def test_an_encoder_that_says_nothing():
    w = World()
    w.kinds = [w.silent, w.good]
    w.show("a")
    w.run(5.9)
    assert not w.sent
    w.run(0.2)
    assert w.made[0].stopped and len(w.sent) == 1 and w.sent[0][1] is True


def test_another_size():
    w = World()
    w.show("a")
    w.run(1)
    w.video.rate(1280, 30, 1500)
    w.run(1)
    assert w.made[0].stopped and w.asked[2:] == (1280, 30, 1500) and w.made[1].pushed == [("a", True)]
    w.video.rate(1280, 30, 1000)                                    # only the bits: the same encoder goes on
    assert len(w.made) == 2 and w.made[1].kbits == [1000]
    w.show("b", (1280, 1024))                                       # the monitor has another size now
    w.run(1)
    assert w.asked[1] == (1280, 1024) and w.made[2].pushed == [("b", True)]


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


def test_whole_pictures_keep_their_own_pace():
    w = World()

    def stills(done, failed):
        encoder = w.good(done, failed)
        encoder.turns, encoder.fps = False, 10
        return encoder
    w.kinds = [stills]
    w.moving(4)
    assert 38 <= len(w.sent) <= 52
    count = len(w.sent)
    w.run(5)
    assert len(w.sent) <= count + 1                                 # each is whole, so none is sent again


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


def test_pause():
    w = World()
    w.moving(1)
    w.video.pause()
    count = len(w.sent)
    w.run(5)
    assert len(w.sent) == count and w.made[0].stopped
    w.show("new")
    w.run(0.5)
    assert w.made[1].pushed == [("new", True)] and len(w.sent) == count + 1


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
