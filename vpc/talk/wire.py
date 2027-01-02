"""The voice packets of a conversation (SPEC talk 5.2): their form, what a receiver takes of them and over which line a
sender puts them. No `gi`: the agent's Python reads them too."""
import collections

from ..screen.frames import HEADER

VOICE = 4                   # the kind in the head of contracts 14.1
MOST = 5                    # packets in one message
LONGEST = 400               # bytes of one Opus packet
RECENT = 250                # packet numbers in 5 s
NORMAL, SLOW = 24, 16       # kbit/s
PLAYED, BURST = 100, 250    # packets: played in a second, and at once after what waited on the way


def pack(first: int, packets: list[bytes]) -> bytes:
    return HEADER.pack(VOICE, len(packets), 0, first, 0) + b"".join(
        len(one).to_bytes(2, "little") + one for one in packets)


def unpack(message: bytes) -> list[tuple[int, bytes]]:
    """(number, packet) of each one; empty for a message that does not fit in every way."""
    if len(message) < HEADER.size:
        return []
    kind, count, zero, first, unused = HEADER.unpack_from(message)
    if kind != VOICE or not 1 <= count <= MOST or zero or unused or not first:
        return []
    packets, at = [], HEADER.size
    for number in range(first, first + count):
        length = int.from_bytes(message[at:at + 2], "little")
        at += 2
        if not 1 <= length <= LONGEST or at + length > len(message):
            return []
        packets.append((number, bytes(message[at:at + length])))
        at += length
    return packets if at == len(message) else []


class Newer:
    """The receiver: it takes each number once and only forwards, so doubles go, repeats repair losses and the quicker
    line wins."""

    def __init__(self):
        self._highest, self._via = 0, "relay"
        self._taken: collections.deque = collections.deque()

    def take(self, message: bytes, via: str) -> list[tuple[int, bytes]]:
        new = [(number, packet) for number, packet in unpack(message) if number > self._highest]
        if new:
            self._highest, self._via = new[-1][0], via
            self._taken.extend(number for number, _ in new)
            while self._taken[0] <= self._highest - RECENT:
                self._taken.popleft()
        return new

    def heard(self) -> dict:
        of = min(self._highest, RECENT)
        lost = round(100 * (of - len(self._taken)) / of) if of else 0
        return {"seq": self._highest, "lost": lost, "via": self._via}


class Bucket:
    """The limit on what is played (a token bucket). His app sends 50 packets a second; a flood would be held as memory
    of the sound program for as long as the line stays."""

    def __init__(self):
        self._left, self._at = BURST, 0.0

    def take(self, now: float) -> bool:
        """Whether this packet may be played."""
        self._left = min(BURST, self._left + (now - self._at) * PLAYED)
        self._at = now
        if self._left < 1:
            return False
        self._left -= 1
        return True


class Sender:
    """The table of 5.2 and the rule below it. relay(message) and direct(message) answer False when too much waits on
    that line, rate(kbit) sets the encoder. `direct_open` is set by whoever owns the direct line."""

    def __init__(self, relay, direct, rate):
        self._relay, self._direct, self._rate = relay, direct, rate
        self.weak = self.direct_open = False
        self._last_four: collections.deque = collections.deque(maxlen=4)
        self._newest = self._unsent = self._good = 0
        self._via, self._behind = "relay", 0
        # the last number that went over the socket, the one that is waited for, and where the waiting ends
        self._sent = self._waited = self._until = 0

    @property
    def _direct_only(self) -> bool:
        return self.weak and self.direct_open and self._via == "direct" and self._behind <= 75

    @property
    def socket(self) -> bool:
        """May voice go over the socket now."""
        return not self._direct_only and self._newest >= self._until

    def put(self, packet: bytes) -> None:
        self._newest += 1
        self._unsent += 1
        self._last_four.append(packet)
        if self._direct_only:
            if self._unsent >= 2:
                self._direct(self._message(4))
                self._unsent = 0
        elif self._newest < self._until:
            self._unsent = 0                            # words are lost rather than late
        elif not self.weak or self._unsent >= 3:
            if not self.weak and self.direct_open:
                self._direct(self._message(2))
            if self._relay(self._message(self._unsent)):
                self._sent = self._newest
            self._unsent = 0

    def heard(self, message: dict) -> None:
        """What the other side says it has; anything else than that changes nothing."""
        seq, lost, via = (message.get(name) for name in ("seq", "lost", "via"))
        if type(seq) is not int or seq < 0 or type(lost) not in (int, float) or not -1e9 < lost < 1e9 \
                or via not in ("direct", "relay"):      # no isfinite: it raises for an integer of 400 digits
            return
        behind = self._newest - seq
        if self.weak:
            self._good = self._good + 1 if lost < 3 and behind < 50 else 0
            if self._good == 10:
                self.weak = False
                self._rate(NORMAL)
        elif lost >= 10 or behind > 75:
            self.weak, self._good = True, 0
            self._rate(SLOW)
        self._via, self._behind = via, behind
        if seq >= self._waited:
            self._until = 0
        # not again for a number that was waited for already: the 5 s are the most
        if behind > 75 and seq < self._sent and self._sent > self._waited:
            self._waited, self._until = self._sent, self._newest + RECENT

    def _message(self, count: int) -> bytes:
        packets = list(self._last_four)[-count:]
        return pack(self._newest - len(packets) + 1, packets)
