"""NVIDIA's cards beside the main loop. Their part of GStreamer wakes every card of the PC while it loads: 2 to 10 s, measured
on girni with three. Opening an encoder takes half a second, and seconds while another program wakes a card. On the main loop
no key would go in or up for so long, and the watchdog of the child is set to 15 s. Another encoder makes the pictures until
the cards are ready (`recipes.now`)."""
from concurrent.futures import ThreadPoolExecutor

import gi

gi.require_version("Gst", "1.0")
from gi.repository import Gst  # noqa: E402

from .loop import soon, tried  # noqa: E402
from .recipes import idle_cards  # noqa: E402

# GStreamer loads one part at a time, so whatever the child may need in those seconds is loaded before: for a picture, for
# the direct path, for sound. It all takes a tenth of a second.
BEFORE = ("capsfilter", "appsrc", "videoconvert", "videoscale", "h264parse", "x264enc", "openh264enc", "vp8enc", "jpegenc",
          "vah264enc", "pipewiresrc", "webrtcbin", "rtpbin", "rtpstorage", "nicesrc", "dtlssrtpenc", "srtpenc", "sctpenc",
          "pulsesrc", "audioconvert", "audioresample", "opusenc")


class Cards:
    def __init__(self):
        self._worker = ThreadPoolExecutor(1)
        self._ready = self._begun = False
        self._order: list[int] = []
        self._tell = None

    def beside(self, call) -> None:
        """One after the other: the old encoder has let go of the card before the new one asks for it."""
        self._worker.submit(tried, call)

    def idle(self) -> list[int]:
        """The least busy card first, as it was when this was asked the last time: nvidia-smi can take seconds."""
        if self._ready:
            self.beside(self._ask)
        return self._order

    def _ask(self) -> None:
        self._order = idle_cards()

    def ready(self, tell) -> bool:
        """tell(): they are, on the main loop. Only the last one who asked hears it."""
        self._tell = tell
        if not self._begun:
            self._begun = True
            self.beside(self._load)
        return self._ready

    def _load(self) -> None:
        try:
            for name in (*BEFORE, "nvh264enc"):
                if part := Gst.ElementFactory.find(name):
                    part.load()
            self._ask()
        finally:                               # one that does not load fails again when it is opened, and the next is tried
            soon(self._over)

    def _over(self) -> None:
        self._ready = True
        self._tell()
