"""The sound of one conversation (SPEC talk 5.6): Opus packets to the loudspeaker, the room through the echo canceller
into Opus packets. Runs under /usr/bin/python3; every call, in and back, happens on the main loop."""
import os
import struct
import sys
import time

import gi

gi.require_version("Gst", "1.0")
from gi.repository import GLib, Gst  # noqa: E402

from ..screen.loop import every, soon  # noqa: E402
from ..screen.sound import STRICT  # noqa: E402
from . import echo  # noqa: E402
from .chain_ref import SAMPLES, SINK_WAIT, Played, Stream  # noqa: E402

PARTS = ("appsrc", "appsink", "audioconvert", "audioresample", "tee", "queue", "pulsesrc", "pulsesink", "opusenc",
         "opusdec", "rtpopusdepay", "rtpjitterbuffer", "audiobuffersplit")
RTP = struct.Struct(">BBHII")               # version, payload type, sequence, time, source
FRAME_NS = 20_000_000
# The canceller cannot take away an echo that comes before its reference. A sound card that reports its delay a few ms
# wrong would do that, so the reference runs 20 ms ahead; the canceller reaches back 256 ms.
LEAD = SAMPLES
KEPT = 0.04         # seconds of the microphone that `pulsesrc` keeps: when the PC stood still for longer, some are lost
# no media.role on any of them: some PCs silence every other program for the role "phone"
SPEAKER = ("appsrc name=in is-live=true do-timestamp=true format=time "
           "caps=application/x-rtp,media=audio,clock-rate=48000,encoding-name=OPUS,payload=96 ! "
           "rtpjitterbuffer latency=100 do-lost=true ! rtpopusdepay ! opusdec plc=true ! "
           "audioconvert ! audioresample ! tee name=both "
           "both. ! queue ! pulsesink name=device client-name=docketrun-assist buffer-time=60000 latency-time=10000 "
           "volume=1.0 mute=false "                     # not the mute that the sound server kept from an earlier line
           "both. ! queue ! audioconvert ! audioresample ! audio/x-raw,format=S16LE,rate=16000,channels=1 ! "
           "appsink name=out emit-signals=true sync=false async=false")
MICROPHONE = ("pulsesrc name=device client-name=docketrun-assist buffer-time=40000 latency-time=10000 ! "
              # A thread of its own for the rest: what `pulsesrc` holds only 40 ms of is lost when its reader is later,
              # and each buffer's question to the sound server can take longer. A loss moves the echo off its reference.
              "queue ! audioconvert ! "
              "audioresample ! audio/x-raw,format=S16LE,rate=16000,channels=1 ! "
              "audiobuffersplit output-buffer-duration=1/50 ! appsink name=out emit-signals=true sync=false")
ENCODER = ("appsrc name=in is-live=true format=time "
           "caps=audio/x-raw,format=S16LE,layout=interleaved,rate=16000,channels=1 ! "
           "opusenc name=opus audio-type=voice frame-size=20 dtx=false ! appsink name=out emit-signals=true sync=false")


def available() -> bool:
    Gst.init(None)
    return echo.available() and all(Gst.ElementFactory.find(part) for part in PARTS)


def _listed(kind: str) -> set:
    """The names of the sound server's devices of one kind, asked anew: for a name that it does not know, it would
    hand out another device."""
    factory = Gst.DeviceProviderFactory.find("pulsedeviceprovider")
    provider = factory.get() if factory else None
    if provider is None or not provider.start():
        return set()
    try:
        made = [one.create_element(None) for one in provider.get_devices() if one.get_device_class() == kind]
        return {element.get_property("device") for element in made if element is not None}
    finally:
        provider.stop()


class Chain:
    def __init__(self, mic: str, speaker: str, send, gone):
        """send(packet) for each 20 ms of the room; gone("device" or "failed") once, when the chain closed itself."""
        Gst.init(None)
        self._mic_name, self._speaker_name, self._send, self._gone = mic, speaker, send, gone
        self._speaker = self._mic = self._encoder = self._echo = None
        self._over, self._kbit = False, 24
        self._played = Played()

    def start(self) -> None:
        """The loudspeaker."""
        if self._speaker or self._over:
            return
        if self._speaker_name not in _listed("Audio/Sink"):
            return self._lose("device")
        try:
            self._speaker = pipe = self._pipeline(SPEAKER, self._reference, self._speaker_name)
        except GLib.Error as error:             # a part of GStreamer is not installed
            return self._lose("failed", error.message)
        self._sounding = Stream(SINK_WAIT)
        pipe.set_state(Gst.State.PLAYING)
        every(0.5, lambda: self._still(pipe))

    def listen(self, on: bool) -> None:
        """Opens or ends the recording."""
        if not on:
            return self._hush()
        if self._mic or self._over:
            return
        if self._mic_name not in _listed("Audio/Source"):
            return self._lose("device")
        try:
            self._echo = self._echo or echo.Echo()      # what it learned of the room stays for the conversation
            self._encoder = self._pipeline(ENCODER, self._encoded)
            self._mic = self._pipeline(MICROPHONE, self._sample, self._mic_name)
        except (GLib.Error, OSError) as error:
            return self._lose("failed", str(error))
        self._heard, self._frames = Stream(), 0
        self._encoder.get_by_name("opus").set_property("bitrate", self._kbit * 1000)
        self._encoder.set_state(Gst.State.PLAYING)
        self._mic.set_state(Gst.State.PLAYING)

    def play(self, seq: int, packet: bytes) -> None:
        if self._speaker:
            head = RTP.pack(0x80, 96, seq & 0xFFFF, seq * 960 & 0xFFFFFFFF, 0x54414C4B)
            self._speaker.get_by_name("in").emit("push-buffer", Gst.Buffer.new_wrapped(head + packet))

    def rate(self, kbit: int) -> None:
        self._kbit = kbit
        if self._encoder:
            self._encoder.get_by_name("opus").set_property("bitrate", kbit * 1000)

    def silence(self) -> None:
        """Forgets what waits to be played: the loudspeaker's side starts anew."""
        if self._speaker:
            self._speaker = self._drop(self._speaker)
            self._played = Played()
            self.start()

    def close(self) -> None:
        self._over = True
        self._hush()
        self._speaker = self._drop(self._speaker)
        if self._echo:
            self._echo.close()

    def _pipeline(self, text: str, sample, device: str | None = None):
        os.environ["PULSE_PROP"] = STRICT
        pipe = Gst.parse_launch(text)
        pipe.use_clock(Gst.SystemClock.obtain())    # one clock, so that the times of both directions can be compared
        if device is not None:
            pipe.get_by_name("device").set_property("device", device)     # not in the text: a name may hold anything
        pipe.get_by_name("out").connect("new-sample", sample, pipe)
        bus = pipe.get_bus()
        bus.add_signal_watch()
        bus.connect("message::error", self._broke, pipe)
        return pipe

    @staticmethod
    def _drop(pipe) -> None:
        if pipe:
            pipe.get_bus().remove_signal_watch()
            pipe.set_state(Gst.State.NULL)

    def _hush(self) -> None:
        self._mic = self._drop(self._mic)           # ended, not only thrown away
        self._encoder = self._drop(self._encoder)

    def _lose(self, reason: str, why: str = "") -> None:
        if not self._over:
            if why:
                print(f"vpc-talk: sound: {why}", file=sys.stderr, flush=True)
            self.close()
            soon(self._gone, reason)

    def _broke(self, _, message, pipe) -> None:
        if pipe in (self._speaker, self._mic, self._encoder):
            factory = message.src.get_factory()
            part = factory.get_name() if factory is not None else "?"
            device = part in ("pulsesrc", "pulsesink")
            error, debug = message.parse_error()
            # the message alone is often only "Internal data stream error."; the cause stands in the last line of `debug`
            more = (debug or "").strip().rsplit("\n", 1)[-1]
            self._lose("device" if device else "failed", f"{part}: {error.message}" + (f" ({more})" if more else ""))

    def _still(self, pipe) -> bool:
        """The sound server moves a stream to another loudspeaker without a word. Before the first packet there is no
        stream yet, and only the list tells."""
        if pipe is not self._speaker:
            return False
        now = pipe.get_by_name("device").get_property("current-device")
        if now != self._speaker_name if now else self._speaker_name not in _listed("Audio/Sink"):
            self._lose("device")
        return True

    @staticmethod
    def _taken(sink, pipe) -> tuple[int, bytes]:
        """(when on the pipeline's clock, the bytes) of the sample that waits. In a thread of GStreamer."""
        sample = sink.emit("pull-sample")
        buffer = sample.get_buffer()
        running = sample.get_segment().to_running_time(Gst.Format.TIME, buffer.pts)
        return pipe.get_base_time() + running, buffer.extract_dup(0, buffer.get_size())

    def _reference(self, sink, pipe) -> Gst.FlowReturn:
        soon(self._note, pipe, *self._taken(sink, pipe))
        return Gst.FlowReturn.OK

    def _note(self, pipe, when: int, data: bytes) -> None:
        if pipe is self._speaker:
            query = Gst.Query.new_latency()         # it sounds this much after its time
            latency = query.parse_latency()[1] if pipe.query(query) else 0
            self._played.put(self._sounding.place(when + latency, len(data) // 2), data)

    def _sample(self, sink, pipe) -> Gst.FlowReturn:
        heard = pipe.get_by_name("device").get_property("current-device")
        soon(self._frame, pipe, heard, *self._taken(sink, pipe))
        return Gst.FlowReturn.OK

    def _frame(self, pipe, heard: str | None, when: int, data: bytes) -> None:
        if pipe is not self._mic or len(data) != echo.FRAME:
            return
        if heard != self._mic_name:                 # moved, or not told yet: nothing of it is used
            if heard:
                self._lose("device")
            return
        if not self._frames:                        # a kept mute: for a recording the pipeline's text cannot lift it
            pipe.get_by_name("device").set_property("mute", False)
        elif time.monotonic() - self._came > KEPT:
            self._echo.lost()                       # the times tell it up to a second later, or never
        self._came = time.monotonic()
        clean = self._echo.clean(data, self._played.take(self._heard.place(when, SAMPLES) + LEAD))
        buffer = Gst.Buffer.new_wrapped(clean)
        buffer.pts, buffer.duration = self._frames * FRAME_NS, FRAME_NS
        self._frames += 1
        self._encoder.get_by_name("in").emit("push-buffer", buffer)

    def _encoded(self, sink, pipe) -> Gst.FlowReturn:
        soon(self._packet, pipe, self._taken(sink, pipe)[1])
        return Gst.FlowReturn.OK

    def _packet(self, pipe, packet: bytes) -> None:
        if pipe is self._encoder:
            self._send(packet)
