"""What leaves the child: frame heads, parts for the data channel, the window and the bit rate (contracts 14.1 to
14.4)."""
import os
import struct
import threading

import pytest

from vpc.screen import frames
from vpc.screen.flow import Flow


class Clock:
    now = 100.0

    def __call__(self):
        return self.now


def line(trip, seconds=10, fps=30, kbit=4000, capacity=None):
    """A sender that makes a picture whenever it may, and a viewer that answers `trip` later. `capacity` (kbit/s): the
    line takes no more, and what is too much waits in front of it. -> (flow, pictures sent in each second)"""
    clock = Clock()
    flow = Flow(clock, fps, kbit)
    answers, sent, seq, free = [], [], 0, clock.now
    for step in range(seconds * 1000):
        clock.now = 100 + step / 1000
        while answers and answers[0][0] <= clock.now:
            flow.ack(answers.pop(0)[1])
        if step % round(1000 / fps) == 0 and not flow.full:
            seq += 1
            flow.sent(seq, int(flow.kbit * 125 / fps))
            sent.append(step // 1000)
            free = max(free, clock.now) + (flow.kbit / fps / capacity if capacity else 0)
            answers.append((free + trip, seq))
    return flow, [sent.count(second) for second in range(seconds)]


def test_a_long_line_does_not_slow_the_picture_down():
    """Through the server an acknowledgement takes 0.36 s: 30 pictures a second still go out (contracts 14.2)."""
    flow, seconds = line(0.36)
    assert flow.window == 12
    assert min(seconds[1:]) >= 28
    assert flow.kbit == 4000


@pytest.mark.parametrize("trip,window", [(0.005, 2), (0.05, 3), (0.19, 7), (0.36, 12), (2.0, 16)])
def test_window(trip, window):
    assert line(trip)[0].window == window


def test_nobody_answers():
    clock = Clock()
    flow = Flow(clock, 30, 4000)
    for seq in range(1, 5):
        assert not flow.full
        flow.sent(seq, 1000)
    clock.now += 3600
    assert flow.full
    flow.lost()                                 # the app asked for a key frame: it has thrown away what it had
    assert not flow.full


def test_an_answer_counts_for_all_before_it():
    clock = Clock()
    flow = Flow(clock, 30, 4000)
    for seq in range(1, 5):
        flow.sent(seq, 1000)
    clock.now += 0.04
    flow.ack(3)
    flow.ack(3)
    flow.ack(2)
    assert len(flow._way) == 1 and flow.trip == pytest.approx(0.04)


def test_a_weak_line_gets_less_and_a_good_one_more_again():
    flow, seconds = line(0.05, seconds=20, kbit=4000, capacity=1000)
    assert 300 <= flow.kbit < 1500 and seconds[-1] >= 20
    clock = flow._clock
    seq, before = 10 ** 6, flow.kbit
    for _ in range(30 * 60):
        seq += 1
        flow.sent(seq, 1000)
        clock.now += 0.04
        flow.ack(seq)
    assert before < flow.kbit == 4000


def test_a_very_weak_line_is_met_in_one_step():
    """Each step costs some encoders a key frame, which is the last thing such a line can use."""
    clock = Clock()
    flow = Flow(clock, 30, 4000)
    steps, answers, free, seq = [], [], clock.now, 0
    for step in range(10_000):
        clock.now = 100 + step / 1000
        while answers and answers[0][0] <= clock.now:
            if flow.ack(answers.pop(0)[1]):
                steps.append(flow.kbit)
        if step % 33 == 0 and not flow.full:
            seq += 1
            size = int(flow.kbit * 125 / 30)
            flow.sent(seq, size)
            free = max(free, clock.now) + size / 125 / 500          # 500 kbit/s
            answers.append((free + 0.05, seq))
    assert 300 <= steps[0] <= 500 and len(steps) <= 3 and max(steps) <= 550


def test_not_more_bytes_on_their_way_than_the_line_takes():
    """Pictures that came out too large would pile up, although they are few. A key frame has to go anyway."""
    clock = Clock()
    flow = Flow(clock, 30, 4000)
    flow.sent(1, 1000)
    clock.now += 0.36
    flow.ack(1)
    flow.sent(2, 300_000, key=True)
    count = 2
    while not flow.full:
        count += 1
        flow.sent(count, 40_000)
    assert flow.window == 12 and count == 2 + 7                     # 4000 kbit/s for 0.36 s and 0.15 s: 255 kB
    flow.lost()
    flow.sent(count + 1, 900_000)
    assert not flow.full                                            # two may always be on their way (contracts 14.2)


def test_a_hiccup_is_not_a_weak_line():
    """Large pictures one at a time, some of them late: only what queues behind another tells how much a line takes."""
    clock = Clock()
    flow = Flow(clock, 30, 4000)
    for seq, (left, took) in enumerate(((0, 0.01), (0.1, 0.15), (1.0, 0.01), (1.1, 0.15), (2.0, 0.01)), 1):
        clock.now = 100 + left
        flow.sent(seq, 5000)
        clock.now += took
        assert not flow.ack(seq)
    assert flow.kbit == 4000


def test_somebody_types_on_a_restless_line():
    """Small pictures that come late: fewer bits would only make the text blurred."""
    clock = Clock()
    flow = Flow(clock, 30, 4000)
    for seq in range(1, 300):
        flow.sent(seq, 200)
        clock.now += 0.3 if seq % 7 == 0 else 0.05
        assert not flow.ack(seq)
        clock.now += 0.1
    assert flow.kbit == 4000


def test_steps_of_the_bit_rate():
    clock = Clock()
    flow = Flow(clock, 30, 1000)

    def picture(seq, delay, **how):
        flow.sent(seq, 20_000, **how)
        clock.now += delay
        return flow.ack(seq)
    assert not picture(1, 0.1)
    clock.now += 1
    assert not picture(2, 0.24)
    assert picture(3, 0.26) and flow.kbit == pytest.approx(700)
    clock.now += 0.7
    assert not picture(4, 0.26)                 # within the same second: the step has to show first
    assert not picture(5, 0.9, key=True)        # a key frame is large on every line
    for seq in range(6, 20):
        clock.now += 1
        picture(seq, 0.4)
    assert flow.kbit == 300                     # never less
    clock.now += 1
    assert not picture(20, 0.1)
    clock.now += 2.7
    assert not picture(21, 0.1)
    clock.now += 0.2
    assert picture(22, 0.1) and flow.kbit == pytest.approx(345)


def test_asking_for_more_does_not_make_a_weak_line_strong():
    clock = Clock()
    flow = Flow(clock, 30, 1000)
    flow.ask(30, 3000)
    assert flow.kbit == 3000
    flow.kbit = 500.0
    flow.ask(30, 4000)
    assert flow.kbit == 500 and flow.asked == 4000
    flow.ask(10, 200)
    assert flow.kbit == 200


# ---- bytes

KEY = b"\0\0\0\1\x09\x10" + b"\0\0\0\1\x67\x42\xc0\x28\x95" + b"\0\0\0\1\x68\xce" + b"\0\0\1\x65" + b"\x88" * 40


def test_media_head():
    assert frames.media(1, True, 7, 1234, b"ab") == bytes([1, 1, 0, 0, 7, 0, 0, 0, 0xD2, 4, 0, 0]) + b"ab"
    assert frames.media(2, False, 2 ** 32 + 5, 0, b"")[:8] == bytes([2, 0, 0, 0, 5, 0, 0, 0])


def test_what_is_a_key_frame():
    assert frames.h264_key(KEY) and frames.h264_codec(KEY) == "avc1.42C028"
    plain_i = KEY.replace(b"\0\0\1\x65", b"\0\0\1\x61")         # x264 calls this one a key frame too
    assert not frames.h264_key(plain_i)
    assert frames.h264_codec(b"\0\0\1\x61\x88\x88") is None
    assert not frames.h264_key(b"") and frames.h264_codec(b"\0\0\1") is None


def test_the_search_ends_with_the_first_slice():
    data = b"\0\0\1\x41" + b"\0\0\1\x65" * 3
    assert [kind for kind, _ in frames.units(data)] == [1]


@pytest.mark.parametrize("size", [0, 1, 16376, 16377, 100_000])
def test_parts(size):
    message = os.urandom(size)
    found = frames.parts(9, message)
    assert all(len(one) <= 16384 for one in found)
    heads = [struct.unpack("<IHH", one[:8]) for one in found]
    assert heads == [(9, place, len(found)) for place in range(len(found))]
    assert b"".join(one[8:] for one in found) == message


def test_a_slow_agent_holds_up_nothing_and_gets_no_old_sound():
    read, write = os.pipe()
    ended = threading.Event()
    out = frames.Out(write, ended.set)
    out.put(frames.VIDEO, b"v" * 200_000)       # more than a pipe takes
    for number in range(50):
        out.put(frames.AUDIO, bytes([number]))
    out.say({"t": "pointer", "x": 0.5})
    got = b""
    while not got.endswith(b"}"):
        got += os.read(read, 65536)
    kinds, at = [], 0
    while at < len(got):
        size, kind = struct.unpack(">IB", got[at:at + 5])
        kinds.append((kind, got[at + 5:at + 5 + size]))
        at += 5 + size
    assert [kind for kind, _ in kinds] == [1] + [2] * 10 + [0]
    assert [data[0] for kind, data in kinds if kind == 2] == list(range(40, 50))
    os.close(read)
    out.put(frames.VIDEO, b"x")
    assert ended.wait(5)
    os.close(write)
