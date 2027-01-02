"""What the loudspeaker plays, and when: the canceller needs the 20 ms that sounded while the microphone heard its
20 ms. A place is a number of samples at 16 kHz on the one clock of both pipelines. No `gi`."""
import collections

RATE = 16000
SAMPLES = 320
# below 40 ms of difference GStreamer writes one piece right after the other, whatever their times say
SLACK = RATE * 40 // 1000
# and `pulsesink` moves only when that much difference has lasted this long (its `discont-wait`): a reference that
# moved at once would leave what the loudspeaker plays, and the canceller would have to learn the room anew
SINK_WAIT = RATE


class Stream:
    """The place of each next piece of one stream. `wait`: for how many samples the times have to differ before the
    stream follows them; the times of a microphone say what was lost, and are followed at once."""

    def __init__(self, wait: int = 0):
        self._next, self._wait, self._since = None, wait, None

    def place(self, nanoseconds: int, samples: int) -> int:
        stamped = nanoseconds * RATE // 1_000_000_000
        at = stamped if self._next is None else self._next
        if abs(stamped - at) <= SLACK:
            self._since = None
        else:
            if self._since is None:
                self._since = stamped
            if stamped - self._since >= self._wait:
                at, self._since = stamped, None
        self._next = at + samples
        return at


class Played:
    def __init__(self):
        self._pieces: collections.deque = collections.deque()      # (place, bytes), in order of their places

    def put(self, at: int, data: bytes) -> None:
        while self._pieces and self._pieces[-1][0] >= at:   # the times went back: the sink writes over these
            self._pieces.pop()
        self._pieces.append((at, data))
        while self._pieces[0][0] < at - 2 * RATE:           # nobody asks for them without a microphone
            self._pieces.popleft()

    def take(self, at: int) -> bytes:
        """The 320 samples from `at` on; silence where nothing was played. Every call asks for a later place."""
        out = bytearray(SAMPLES * 2)
        while self._pieces and self._pieces[0][0] + len(self._pieces[0][1]) // 2 <= at:
            self._pieces.popleft()
        for start, data in self._pieces:
            first, end = max(start, at), min(start + len(data) // 2, at + SAMPLES)
            if start >= at + SAMPLES:
                break
            if end > first:
                out[2 * (first - at):2 * (end - at)] = data[2 * (first - start):2 * (end - start)]
        return bytes(out)
