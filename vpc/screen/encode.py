"""One encoder at work: a GStreamer pipeline of its own, raw pictures in, encoded ones out on the main loop."""
from dataclasses import dataclass

import gi

gi.require_version("Gst", "1.0")
gi.require_version("GstVideo", "1.0")
from gi.repository import Gst, GstVideo  # noqa: E402

from . import frames  # noqa: E402
from .loop import note, soon  # noqa: E402
from .recipes import STILL_WIDTH, STILLS, Recipe, fit, recipes  # noqa: E402

# The desktop's colours carry the curve of sRGB. The converter of a graphics chip would turn them into the one of video
# and lift every dark grey (31 became 41), while a browser shows the values as they are. So they are declared as video.
COLOUR = "1:1:5:1"
WHOLE = Gst.BufferCopyFlags.FLAGS | Gst.BufferCopyFlags.META | Gst.BufferCopyFlags.MEMORY


@dataclass
class Raw:
    """One picture of the desktop. The buffer belongs to whoever captured it and is written again once we let go."""
    buffer: Gst.Buffer
    size: tuple
    format: str = "BGRx"


def installed() -> list[str]:
    found = Gst.ElementFactory.list_get_elements(Gst.ELEMENT_FACTORY_TYPE_VIDEO_ENCODER, Gst.Rank.NONE)
    return sorted(one.get_name() for one in found)


def encoders(codecs: list[str], raw: Raw, maxw: int, fps: int, kbit: int) -> list:
    """What Video tries one after the other."""
    def opener(recipe: Recipe):
        return lambda done, failed: Encoder(recipe, raw, maxw, fps, kbit, done, failed)
    return [opener(one) for one in recipes(codecs, installed(), kbit)]


class Encoder:
    def __init__(self, recipe: Recipe, raw: Raw, maxw: int, fps: int, kbit: int, done, failed):
        self.turns, self.smooth, self.kbit, self.fps = recipe.turns, recipe.smooth, kbit, fps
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
        self._out.connect("new-sample", self._sample)
        self._bus = self._pipe.get_bus()
        self._bus.add_signal_watch()
        self._bus.connect("message::error", lambda _, message: note("an encoder", message) or failed("an error"))
        if self._pipe.set_state(Gst.State.PLAYING) == Gst.StateChangeReturn.FAILURE:
            self.stop()
            raise RuntimeError("the encoder does not start")

    def push(self, raw: Raw, key: bool) -> None:
        self._in_use = raw                      # nobody writes into it before it is encoded
        if key and self.turns:
            self._keys += 1
            wanted = GstVideo.video_event_new_upstream_force_key_unit(Gst.CLOCK_TIME_NONE, True, self._keys)
            self._out.send_event(wanted)
        whole = raw.buffer.get_size()
        self._in.emit("push-buffer", raw.buffer.copy_region(WHOLE, 0, whole))   # the same memory without its old time

    def rate(self, kbit: int) -> None:
        self.kbit = kbit
        if self.turns:
            self._enc.set_property(self._recipe.bits, kbit * self._recipe.factor)

    def stop(self) -> None:
        self._bus.remove_signal_watch()
        self._pipe.set_state(Gst.State.NULL)
        self._in_use = None

    def _sample(self, out) -> Gst.FlowReturn:
        """In a thread of GStreamer."""
        buffer = out.emit("pull-sample").get_buffer()
        soon(self._ready, buffer.extract_dup(0, buffer.get_size()))
        return Gst.FlowReturn.OK

    def _ready(self, data: bytes) -> None:
        self._in_use = None
        self._done(*frames.encoded(data))
