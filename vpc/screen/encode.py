"""One encoder at work: a GStreamer pipeline of its own, raw pictures in, encoded ones out on the main loop."""
import collections
from dataclasses import dataclass

import gi

gi.require_version("Gst", "1.0")
gi.require_version("GstVideo", "1.0")
from gi.repository import Gst, GstVideo  # noqa: E402

from . import frames  # noqa: E402
from .cards import Cards  # noqa: E402
from .loop import note, soon  # noqa: E402
from .recipes import STILL_WIDTH, STILLS, Recipe, fit, now, recipes  # noqa: E402

# The desktop's colours carry the curve of sRGB. The converter of a graphics chip would turn them into the one of video
# and lift every dark grey (31 became 41), while a browser shows the values as they are. So they are declared as video.
COLOUR = "1:1:5:1"
WHOLE = Gst.BufferCopyFlags.FLAGS | Gst.BufferCopyFlags.META | Gst.BufferCopyFlags.MEMORY
# Encoder elements that answered another bit rate with a key frame nobody asked for (NVIDIA's on GStreamer 1.20).
_PAYS: set = set()
_cards = Cards()


@dataclass
class Raw:
    """One picture of the desktop. The buffer belongs to whoever captured it and is written again once we let go."""
    buffer: Gst.Buffer
    size: tuple
    format: str = "BGRx"


def installed() -> list[str]:
    found = Gst.ElementFactory.list_get_elements(Gst.ELEMENT_FACTORY_TYPE_VIDEO_ENCODER, Gst.Rank.NONE)
    return sorted(one.get_name() for one in found)


def encoders(codecs: list[str], raw: Raw, maxw: int, fps: int, kbit: int, better) -> list:
    """What Video tries one after the other. better(): it is worth asking again."""
    def opener(recipe: Recipe):
        return lambda done, failed: Encoder(recipe, raw, maxw, fps, kbit, done, failed)
    return [opener(one) for one in now(recipes(codecs, installed(), kbit, _cards.idle), lambda: _cards.ready(better))]


class Encoder:
    def __init__(self, recipe: Recipe, raw: Raw, maxw: int, fps: int, kbit: int, done, failed):
        self.turns, self.kbit, self.fps = recipe.turns, kbit, fps
        if not self.turns:
            maxw, self.fps = min(maxw, STILL_WIDTH), min(fps, STILLS)
        self.size = fit(raw.size, maxw)
        self._recipe, self._done, self._in_use, self._keys = recipe, done, None, 0
        self._pipe = Gst.parse_launch(
            f"appsrc name=in is-live=true format=time do-timestamp=true caps=video/x-raw,format={raw.format},"
            f"width={raw.size[0]},height={raw.size[1]},framerate={self.fps}/1,colorimetry={COLOUR} ! "
            + recipe.chain.format(kbit=kbit, tenth=max(1, kbit // 10), fifth=kbit // 5, w=self.size[0], h=self.size[1])
            + " ! appsink name=out sync=false emit-signals=true max-buffers=0")
        self._in, self._out, self._enc = (self._pipe.get_by_name(name) for name in ("in", "out", "enc"))
        self._kind = self._enc.get_factory().get_name()
        self.smooth = recipe.smooth and self._kind not in _PAYS
        self._asked: collections.deque = collections.deque()   # for each picture in the encoder: a key frame wanted?
        self._watch = 0                         # pictures still looked at after another bit rate
        self._out.connect("new-sample", self._sample)
        self._bus = self._pipe.get_bus()
        self._bus.add_signal_watch()
        self._bus.connect("message::error", lambda _, message: note("an encoder", message) or failed("an error"))
        self._failed, self._playing, self._waits = failed, False, None
        if recipe.card:                         # seconds, while another program wakes a card (cards.py)
            _cards.beside(lambda: soon(self._started, self._play()))
        elif self._play():
            self._playing = True
        else:
            self.stop()
            raise RuntimeError("the encoder does not start")

    def _play(self) -> bool:
        return self._pipe.set_state(Gst.State.PLAYING) != Gst.StateChangeReturn.FAILURE

    def _started(self, well: bool) -> None:
        self._playing, waits, self._waits = True, self._waits, None
        if not well:
            self._failed("the encoder does not start")
        elif waits:
            self.push(*waits)

    def push(self, raw: Raw, key: bool) -> None:
        if not self._playing:
            self._waits = raw, key              # there is only one: the next comes after the answer to this
            return
        self._in_use = raw                      # nobody writes into it before it is encoded
        self._asked.append(key)
        if key and self.turns:
            self._keys += 1
            wanted = GstVideo.video_event_new_upstream_force_key_unit(Gst.CLOCK_TIME_NONE, True, self._keys)
            self._out.send_event(wanted)
        whole = raw.buffer.get_size()
        self._in.emit("push-buffer", raw.buffer.copy_region(WHOLE, 0, whole))   # the same memory without its old time

    def rate(self, kbit: int) -> None:
        self.kbit = kbit
        if self.turns:
            value, ceiling = kbit * self._recipe.factor, self._recipe.ceiling
            if ceiling:                         # it makes room first: openh264 refuses a bit rate above it
                self._enc.set_property(ceiling, max(value, self._enc.get_property(ceiling)))
            self._enc.set_property(self._recipe.bits, value)
            self._watch = 2                     # one may have passed the encoder already

    def stop(self) -> None:
        self._bus.remove_signal_watch()
        self._waits = None
        if self._recipe.card:
            _cards.beside(self._end)
        else:
            self._end()

    def _end(self) -> None:
        """Its signals hold us and we hold it: else both stay, one of the card with 20 files, 2 threads and 85 MB."""
        self._pipe.set_state(Gst.State.NULL)
        self._pipe = self._in = self._out = self._enc = self._bus = self._in_use = None

    def _sample(self, out) -> Gst.FlowReturn:
        """In a thread of GStreamer."""
        sample = out.emit("pull-sample")
        if sample:                              # none while the pipeline is being stopped
            buffer = sample.get_buffer()
            soon(self._ready, buffer.extract_dup(0, buffer.get_size()))
        return Gst.FlowReturn.OK

    def _ready(self, data: bytes) -> None:
        self._in_use = None
        key, codec, data = frames.encoded(data)
        asked = self._asked.popleft() if self._asked else True
        if self._watch:
            self._watch -= 1
            if key and not asked:               # from now on only large steps of the bit rate are worth it
                _PAYS.add(self._kind)
                self.smooth, self._watch = False, 0
        self._done(key, codec, data)
