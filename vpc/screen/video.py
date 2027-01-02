"""From the newest raw picture to the viewer. Only the newest one is kept: what the line or the encoder has no time for
is replaced before it is encoded, never after, because every encoded picture builds on the one before it.

The kept picture has two more uses on a screen that stands still. A key frame that the app asks for is made from it at
once. And after a large change, for which there were too few bits, it is encoded again a few times: each time the text
gets sharper, until nothing changes any more."""
from .flow import Flow
from .recipes import WEAK

SCARCE = 0.4                                    # of the bits for one picture: from there on it was short of them
NOTHING = 0.05                                  # so little: the picture is as good as it gets
STILL = 0.1                                     # seconds without a change until the same picture is made sharper
SHARPER = 45                                    # more pictures at most after a large change
EARLY = 0.8                                     # of its turn: a new picture need not wait longer. The capture keeps
                                                # the pace itself, and two clocks of 33 ms would add up their waits
STUCK = 3.0                                     # seconds without an answer of the encoder
FIRST = 6.0                                     # for its first picture, while a graphics card wakes up


class Video:
    """encoders(codecs, raw, maxw, fps, kbit, better): the ones that this PC has, best first, as functions (done(key,
    codec, data), failed(why)) -> an object with .size, .fps, .kbit, .turns (each picture builds on the last), .smooth
    (another bit rate costs no key frame), .push(raw, key), .rate(kbit), .stop(). better(): a better one is ready now."""

    def __init__(self, encoders, after, clock, send, say, config: dict, ended):
        self._encoders, self._after, self._clock = encoders, after, clock
        self._send, self._say, self._ended = send, say, ended
        self._codecs, self.about = config["codecs"], config["about"]
        self.maxw = config["maxw"]
        self.flow = Flow(clock, config["fps"], config["kbit"])
        self._raw = self._encoder = None
        self._left: list = []                   # encoders to try when this one fails
        self._opened = 0                        # counts them, so that a late word of an old one is not heard
        self._fresh = self._key = self._busy = self._skip = False
        self._was_fresh = False
        self._sharpen = self._quiet = 0
        self._next = self._last = self._began = 0.0
        self._start = clock()
        self._told = None
        self.seq = 0
        self._timer = self._pushed = 0
        self._weak = False

    # ---- from outside

    def picture(self, raw) -> None:
        """raw.size is (width, height)."""
        other = self._raw is None or raw.size != self._raw.size
        self._raw, self._fresh = raw, True
        if other or self._encoder is None:
            self._choose()
        self._go()

    def ack(self, seq) -> None:
        if type(seq) is int and self.flow.ack(seq):
            self._bits()
        self._go()

    def key(self) -> None:
        """The app starts afresh with its decoder."""
        self.flow.lost()
        self._key, self._skip = True, self._busy
        self._go()

    def another_path(self) -> None:
        self.flow.another_line()
        self._told = None                       # `video` once more, on the new path
        self._bits()
        self.key()

    def rate(self, maxw: int, fps: int, kbit: int) -> None:
        size = fps != self.flow.fps or maxw != self.maxw
        self.maxw = maxw
        self.flow.ask(fps, kbit)
        if size and self._raw is not None:
            self._choose()
        else:
            self._bits()
        self._go()

    def pause(self) -> None:
        """Keeps no picture: after a pause the first one that comes is new."""
        self._opened += 1
        if self._encoder:
            self._encoder.stop()
        self._encoder = self._raw = None
        self._busy = self._fresh = False
        self._sharpen = 0
        self.flow.lost()

    # ---- the encoder

    def _choose(self) -> None:
        self._left = self._encoders(self._codecs, self._raw, self.maxw, self.flow.fps, int(self.flow.kbit), self._better)
        self._weak = self.flow.kbit < WEAK
        self._open()

    def _better(self) -> None:
        """Not on a line that has become weak meanwhile, nor in a pause: whoever chooses next gets it anyway."""
        if self._encoder is not None and not self._weak:
            self._choose()
            self._go()

    def _bits(self) -> None:
        """The line takes another number of bits. An encoder that would start again for it does so only when it
        matters. And a weak line gets another encoder: NVIDIA's leaves the text blurred there (25 dB, x264 35)."""
        kbit, one = int(self.flow.kbit), self._encoder
        if one is None or kbit == one.kbit:
            return
        other = kbit >= 1.5 * WEAK if self._weak else kbit < WEAK
        if other or not one.smooth and (kbit == self.flow.asked or not 0.75 * one.kbit < kbit < 1.5 * one.kbit):
            self._choose()
        elif one.smooth:
            one.rate(kbit)

    def _open(self) -> None:
        old, self._encoder = self._encoder, None
        if old:
            old.stop()
        self._busy, self._key, self._skip, self._sharpen = False, True, False, 0
        while self._left and self._encoder is None:
            self._opened += 1
            self._began = self._clock()
            try:
                self._encoder = self._left.pop(0)(self._only_now(self._done), self._only_now(self._failed))
            except Exception:                   # not installed, or not for this size
                continue
        if self._encoder is None:
            self._say({"t": "error", "code": "not_supported",
                       "msg": "This PC cannot make a picture that the app shows."})
            self._ended("stopped")

    def _only_now(self, call):
        """The call, as long as the encoder that is opened now is the present one."""
        mine = self._opened
        return lambda *got: mine == self._opened and call(*got)

    def _failed(self, _why) -> None:
        self._open()
        self._go()

    # ---- one picture after the other

    def _go(self) -> None:
        now = self._clock()
        if self._encoder is None or self._raw is None or self._busy:
            return
        if not (self._fresh or self._key or self._sharpen) or self.flow.full:
            return
        turn = 1 / self._encoder.fps
        wait = (self._next if self._fresh or self._key else self._last + (STILL if self._was_fresh else turn)) - now
        turn *= EARLY
        if wait > 0.001:
            self._timer += 1
            mine = self._timer
            self._after(wait, lambda: mine == self._timer and self._go())
            return
        if self._fresh or self._key:
            self._next = max(self._next, now - turn) + turn
        self._was_fresh, self._fresh, self._busy, self._last = self._fresh or self._key, False, True, now
        key, self._key = self._key, False
        self._pushed += 1
        mine = (self._opened, self._pushed)
        self._after(FIRST if now - self._began < FIRST else STUCK,
                    lambda: self._busy and mine == (self._opened, self._pushed) and self._failed("no answer"))
        self._encoder.push(self._raw, key)

    def _done(self, key: bool, codec: str | None, data: bytes) -> None:
        """codec: what the head of this picture says, None when it has none."""
        now, self._busy = self._clock(), False
        skip, self._skip = self._skip and not key, False
        if skip:                                # it went in before the app said that it starts afresh
            self._go()
            return
        self.seq += 1
        about = (codec, *self._encoder.size)
        if codec and about != self._told:
            self._told = about
            self._say({"t": "video", "codec": codec, "w": about[1], "h": about[2], **self.about})
        self.flow.sent(self.seq, len(data), key and self._encoder.turns)
        self._send(1, key, self.seq, int((now - self._start) * 1000), data)
        self._again(len(data))
        self._go()

    def _again(self, size: int) -> None:
        """Whether the same picture goes out once more, sharper."""
        share = size / (self.flow.kbit * 125 / self.flow.fps)
        if not self._encoder.turns:
            return
        if self._was_fresh and share >= SCARCE:
            self._sharpen, self._quiet = SHARPER, 0
        elif self._sharpen:
            self._quiet = self._quiet + 1 if share < NOTHING else 0
            self._sharpen = 0 if self._quiet >= 4 else self._sharpen - 1
