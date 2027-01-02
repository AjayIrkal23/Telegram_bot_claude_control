"""The tone that rings before the microphone opens (SPEC talk 4.3): two rising notes of about a second on the chosen
loudspeaker, in a pipeline of its own that is played to its end."""
import array
import math
import os
import sys

import gi

gi.require_version("Gst", "1.0")
from gi.repository import GLib, Gst  # noqa: E402

from ..screen.loop import soon, tried  # noqa: E402
from ..screen.sound import STRICT  # noqa: E402

RATE = 48000
NOTES = ((660, 0.4), (880, 0.55))           # Hz, seconds
LOUD = 12000                                # of 32767
# no media.role: some PCs silence every other program for the role "phone"
# mute=false: else the sound server puts a mute that it kept for this program on the new stream
PIPE = (f"appsrc name=in format=time caps=audio/x-raw,format=S16LE,layout=interleaved,rate={RATE},channels=1 ! "
        "audioconvert ! audioresample ! pulsesink name=device client-name=docketrun-assist buffer-time=60000 "
        "latency-time=10000 volume=1.0 mute=false")


def _samples() -> bytes:
    out, fade = array.array("h"), RATE // 100       # 10 ms in and out, or each note begins with a click
    for hertz, seconds in NOTES:
        count = int(RATE * seconds)
        out.extend(int(LOUD * min(1, at / fade, (count - at) / fade) * math.sin(2 * math.pi * hertz * at / RATE))
                   for at in range(count))
    return out.tobytes()


def ring(speaker: str, done):
    """done(True) only when the end was reached on `speaker`, not muted. -> a call that ends the tone early."""
    Gst.init(None)
    os.environ["PULSE_PROP"] = STRICT
    try:
        pipe = Gst.parse_launch(PIPE)
    except GLib.Error as error:
        print(f"vpc-talk: tone: {error.message}", file=sys.stderr, flush=True)
        soon(done, False)
        return lambda: None
    device, bus, over = pipe.get_by_name("device"), pipe.get_bus(), []
    device.set_property("device", speaker)          # not in the text: a name may hold anything

    def stop() -> None:
        if not over:
            over.append(True)
            bus.remove_signal_watch()
            pipe.set_state(Gst.State.NULL)

    def ended(good: bool) -> None:
        if not over:
            good = good and device.get_property("current-device") == speaker and not device.get_property("mute")
            stop()
            done(good)

    def broke(_, message) -> None:
        print(f"vpc-talk: tone: {message.parse_error()[0].message}", file=sys.stderr, flush=True)
        tried(ended, False)
    bus.add_signal_watch()
    bus.connect("message::eos", lambda *_: tried(ended, True))
    bus.connect("message::error", broke)
    data = _samples()
    buffer = Gst.Buffer.new_wrapped(data)
    buffer.pts, buffer.duration = 0, len(data) // 2 * Gst.SECOND // RATE
    pipe.set_state(Gst.State.PLAYING)
    pipe.get_by_name("in").emit("push-buffer", buffer)
    pipe.get_by_name("in").emit("end-of-stream")
    return stop
