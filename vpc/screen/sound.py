"""What the PC plays, as Opus packets of 20 ms (contracts 14.2). Never a microphone: the sound server would hand one
out for a name that it does not know, and PulseAudio moves a recording to the microphone when the output goes."""
import os

import gi

gi.require_version("Gst", "1.0")
from gi.repository import GLib, Gst  # noqa: E402

from .loop import every, note, soon  # noqa: E402

FOLLOW = 5                                      # seconds between two looks which output is the present one
STRICT = "node.dont-fallback=true node.dont-reconnect=true"


def output() -> str | None:
    """`<present output>.monitor`, from a fresh list of the sound server, or None."""
    factory = Gst.DeviceProviderFactory.find("pulsedeviceprovider")
    provider = factory.get() if factory else None
    if provider is None or not provider.start():
        return None
    try:
        found = [(one.get_device_class(), one.get_properties(), one.create_element(None))
                 for one in provider.get_devices()]
    finally:
        provider.stop()
    names = [(kind, about.get_value("is-default"), made.get_property("device")) for kind, about, made in found
             if made is not None and about is not None]
    sources = {name for kind, _, name in names if kind == "Audio/Source"}
    present = next((name for kind, first, name in names if kind == "Audio/Sink" and first), None)
    return f"{present}.monitor" if present and f"{present}.monitor" in sources else None


class Sound:
    def __init__(self, send, state, lost):
        """send(data) for each packet, state(on) when it starts and stops, lost() when it stops by itself; all on the
        main loop."""
        self._send, self._state, self._lost = send, state, lost
        self._pipe = None
        self._name: str | None = None
        self._turn = self._tries = 0
        self._opened = 0                # the number of the present pipeline: what an earlier one says is late

    @property
    def on(self) -> bool:
        return self._pipe is not None

    def start(self) -> bool:
        """False when this PC has no output to listen to."""
        if self._pipe:
            return True
        self._tries = 0
        if not self._open(output()):
            return False
        self._state(True)
        turn = self._turn
        every(FOLLOW, lambda: self._follow(turn))
        return True

    def stop(self) -> None:
        if self._pipe:
            self._close()
            self._turn += 1
            self._state(False)

    def _open(self, name: str | None) -> bool:
        if name is None or not name.endswith(".monitor"):
            return False
        os.environ["PULSE_PROP"] = STRICT
        try:
            self._pipe = Gst.parse_launch(
                "pulsesrc name=in client-name=docketrun-assist buffer-time=40000 latency-time=10000 ! audioconvert ! "
                "audioresample ! audio/x-raw,rate=48000,channels=2 ! opusenc bitrate=96000 "
                "bitrate-type=constrained-vbr dtx=true frame-size=20 ! "
                "appsink name=out sync=false emit-signals=true max-buffers=10 drop=true")
        except GLib.Error as error:             # a part of GStreamer is not installed
            print(f"vpc-screen: sound: {error.message}", flush=True)
            return False
        self._source = self._pipe.get_by_name("in")
        self._source.set_property("device", name)       # not in the text: a name may hold anything
        self._name = name
        # A number, never the pipeline: handed to its own signals it would never be freed, with the files that it holds.
        mine = self._opened
        self._pipe.get_by_name("out").connect("new-sample", self._sample, mine)
        bus = self._pipe.get_bus()
        bus.add_signal_watch()
        bus.connect("message::error", lambda _, message: note("sound", message) or mine == self._opened and self._again())
        self._pipe.set_state(Gst.State.PLAYING)
        return True

    def _close(self) -> None:
        pipe, self._pipe = self._pipe, None
        self._opened += 1
        pipe.get_bus().remove_signal_watch()
        pipe.set_state(Gst.State.NULL)

    def _again(self) -> None:
        """The output has gone, or the server has thrown us out, which happens now and then. A few more tries."""
        self._tries += 1
        self._switch(output() if self._tries <= 3 else None)

    def _switch(self, name: str | None) -> None:
        """The same listening from another output; when there is none, it ends and he is told."""
        self._close()
        if not self._open(name):
            self._turn += 1
            self._state(False)
            self._lost()

    def _follow(self, turn: int) -> bool:
        """He may switch from the loudspeakers to his headphones while he listens."""
        if turn != self._turn:
            return False
        name = output()
        if name and name != self._name:
            self._switch(name)
        self._tries = 0
        return turn == self._turn

    def _sample(self, out, mine: int) -> Gst.FlowReturn:
        """In a thread of GStreamer."""
        buffer = out.emit("pull-sample").get_buffer()
        heard = self._source.get_property("current-device")
        soon(self._pass, mine, heard, buffer.extract_dup(0, buffer.get_size()))
        return Gst.FlowReturn.OK

    def _pass(self, mine: int, heard: str | None, data: bytes) -> None:
        if mine == self._opened:
            if heard is not None and heard != self._name:       # moved: nothing of it goes out
                self._again()
            else:
                self._send(data)
