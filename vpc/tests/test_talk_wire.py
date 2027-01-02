"""The packets of a conversation (SPEC talk 5.2): their form, the receiver and the sender. `data/talk/wire.json` is the
contract that the app is tested against as well. No `gi` here."""
import collections
import json
from pathlib import Path

import pytest

from vpc.talk import wire

SAID = json.loads((Path(__file__).parent / "data" / "talk" / "wire.json").read_text())


@pytest.mark.parametrize("one", SAID["messages"], ids=lambda one: one["what"])
def test_message(one):
    message = bytes.fromhex(one["message"])
    packets = [(number, bytes.fromhex(packet)) for number, packet in one["packets"]]
    assert wire.unpack(message) == packets
    if packets:
        assert wire.pack(packets[0][0], [packet for _, packet in packets]) == message


class Lines:
    """A sender with both of its lines, and what went over them."""

    def __init__(self, accepts: bool = True):
        self.relayed, self.directed, self.rates, self.accepts = [], [], [], accepts
        self.sender = wire.Sender(self._relay, lambda message: not self.directed.append(message), self.rates.append)
        self.count = 0

    def _relay(self, message) -> bool:
        if self.accepts:
            self.relayed.append(message)
        return self.accepts

    def put(self, number: int = 1) -> None:
        for _ in range(number):
            self.count += 1
            self.sender.put(b"x" * 60)

    def hear(self, lost: int = 0, via: str = "relay", behind: int = 0) -> None:
        self.sender.heard({"t": "heard", "seq": self.count - behind, "lost": lost, "via": via})


def numbers(messages) -> list:
    return [[number for number, _ in wire.unpack(message)] for message in messages]


@pytest.mark.parametrize("one", SAID["weak"], ids=lambda one: one["what"])
def test_weak(one):
    lines = Lines()
    lines.sender.direct_open = True
    steps = zip(one["newest"], one["heard"], one["weak"], one["socket"])
    assert len({len(one[name]) for name in ("newest", "heard", "weak", "socket")}) == 1
    for at, (newest, heard, weak, socket) in enumerate(steps):
        lines.put(newest - lines.count)
        lines.sender.heard(heard)
        assert (lines.sender.weak, lines.sender.socket) == (weak, socket), f"step {at}"


def test_normal_sends_each_packet_at_once():
    lines = Lines()
    lines.put(2)
    assert numbers(lines.relayed) == [[1], [2]] and not lines.directed       # no direct line yet
    lines.sender.direct_open = True
    lines.put(2)
    assert numbers(lines.relayed) == [[1], [2], [3], [4]]
    assert numbers(lines.directed) == [[2, 3], [3, 4]]                       # each with the one before it


def test_weak_over_the_direct_line():
    lines = Lines()
    lines.sender.direct_open = True
    lines.put(10)
    lines.hear(lost=20, via="direct")
    assert lines.rates == [16]
    del lines.relayed[:], lines.directed[:]
    lines.put(4)
    assert not lines.relayed
    assert numbers(lines.directed) == [[9, 10, 11, 12], [11, 12, 13, 14]]
    lines.sender.direct_open = False                                        # it is gone: the socket takes over
    lines.put(3)
    assert numbers(lines.relayed) == [[15, 16, 17]]


def test_weak_over_the_socket():
    lines = Lines()
    lines.sender.direct_open = True
    lines.put(10)
    lines.hear(lost=20)
    del lines.relayed[:], lines.directed[:]
    lines.put(7)
    assert numbers(lines.relayed) == [[11, 12, 13], [14, 15, 16]]
    assert not lines.directed


def test_weak_ends_and_the_rate_comes_back():
    lines = Lines()
    lines.put(100)
    lines.hear(lost=20)
    for _ in range(10):
        lines.hear()
    assert not lines.sender.weak and lines.rates == [16, 24]
    del lines.relayed[:]
    lines.put()
    assert numbers(lines.relayed) == [[101]]


@pytest.mark.parametrize("junk", [{}, {"seq": "1", "lost": 0, "via": "relay"}, {"seq": True, "lost": 0, "via": "relay"},
                                  {"seq": -1, "lost": 50, "via": "relay"}, {"seq": 1, "lost": float("nan"), "via": "x"},
                                  {"seq": 1, "lost": "50", "via": "relay"}, {"seq": 1, "lost": 50},
                                  {"seq": 1, "lost": 10 ** 400, "via": "relay"}])
def test_junk_for_heard_changes_nothing(junk):
    lines = Lines()
    lines.put(200)
    lines.sender.heard(junk)
    assert not lines.sender.weak and lines.sender.socket and not lines.rates


def test_what_the_line_refused_is_not_waited_for():
    lines = Lines(accepts=False)                    # more than 4,000 bytes wait here
    lines.put(100)
    lines.hear(behind=100)
    assert lines.sender.weak and lines.sender.socket


def test_a_socket_that_carries_80_percent():
    """24 kbit/s of message bytes where the normal mode sends 29.6: words are lost, but none comes later and later."""
    step, bytes_a_second = 0, 3000
    queue, free = collections.deque(), 0.0          # (when it has arrived, message)
    waited, held_at, rates, violations = None, 0, [24], []

    def relay(message) -> bool:
        nonlocal free
        if waited is not None and step < held_at + 250:
            violations.append(step)
        free = max(free, step * 0.02) + len(message) / bytes_a_second
        queue.append((free, message))
        return True

    sender = wire.Sender(relay, lambda message: True, rates.append)
    newer, answers, late, weak_at = wire.Newer(), collections.deque(), [], None
    for step in range(1, 4501):                     # 90 s
        now = step * 0.02
        sender.put(b"x" * (60 if rates[-1] == 24 else 40))
        while queue and queue[0][0] <= now:
            for number, _ in newer.take(queue.popleft()[1], "relay"):
                late.append(now - number * 0.02)
        if step % 50 == 0:
            answers.append((step + 5, newer.heard()))
        if answers and answers[0][0] == step:
            heard = answers.popleft()[1]
            last = max((wire.unpack(message)[-1][0] for _, message in queue), default=heard["seq"])
            if waited is not None and heard["seq"] >= waited:
                waited = None
            sender.heard(heard)
            if waited is None and step - heard["seq"] > 75 and heard["seq"] < last:
                waited, held_at = last, step
        weak_at = weak_at or (step if sender.weak else None)
    assert weak_at is not None and weak_at * 0.02 <= 15
    assert max(late) <= 3
    assert not violations, "voice went over the socket before what was stuck there had arrived"
    assert len(late) > 3000                         # and most of it still arrives


def test_newer_gives_each_number_once():
    newer = wire.Newer()
    assert newer.heard() == {"seq": 0, "lost": 0, "via": "relay"}
    one = wire.pack(1, [b"a", b"b"])
    assert newer.take(one, "direct") == [(1, b"a"), (2, b"b")]
    assert newer.take(one, "relay") == []                                   # the slower line
    assert newer.take(wire.pack(2, [b"b", b"c"]), "relay") == [(3, b"c")]
    assert newer.take(wire.pack(1, [b"a"]), "direct") == []                 # late
    assert newer.take(b"junk", "direct") == []
    assert newer.heard() == {"seq": 3, "lost": 0, "via": "relay"}           # the line that brought 3 first


def test_what_is_played_has_a_limit_of_100_packets_a_second_and_250_at_once():
    bucket = wire.Bucket()
    assert sum(bucket.take(1000.0) for _ in range(5000)) == 250          # a flood, or what waited on the way
    assert sum(bucket.take(1001.0) for _ in range(5000)) == 100
    assert sum(bucket.take(2000.0) for _ in range(5000)) == 250          # never more than that is saved up
    assert all(bucket.take(2000.0 + number / 50) for number in range(1, 500))     # his voice: 50 a second


def test_newer_counts_what_never_came_in_the_last_5_seconds():
    newer = wire.Newer()
    for number in range(1, 251):
        newer.take(wire.pack(number, [b"a"]), "relay")
    newer.take(wire.pack(351, [b"a"]), "relay")
    assert newer.heard() == {"seq": 351, "lost": 40, "via": "relay"}
    for number in range(352, 601):
        newer.take(wire.pack(number, [b"a"]), "relay")
    assert newer.heard()["lost"] == 0
