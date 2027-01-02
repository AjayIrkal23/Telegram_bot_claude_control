"""The direct path to the browser (contracts 14.3): it offers, we answer. Pictures go over the channel `video`, messages
over `ctl` and `move`. Loaded only when a viewer offers it; without its three packages everything else still works."""
import json
import threading

import gi

gi.require_version("Gst", "1.0")
gi.require_version("GstSdp", "1.0")
gi.require_version("GstWebRTC", "1.0")
from gi.repository import GLib, Gst, GstSdp, GstWebRTC  # noqa: E402

from .frames import parts  # noqa: E402
from .ice import number_of, numbered, prepare  # noqa: E402
from .loop import later, soon  # noqa: E402

STUN = "stun.cloudflare.com", 3478
OPEN = GstWebRTC.WebRTCDataChannelState.OPEN
IN_TIME = 4                                     # seconds; the app goes on over the socket after as many
STUN_IN = 1                                     # of them for the server's address; inside one network none is needed
LONGEST = 100_000                               # characters of an offer
LARGEST = 65_000                                # bytes of a message: a channel closes on one of more than 64 KiB
STALE = 200_000                                 # bytes that wait: sound on top of them would come too late
LOOKUPS = 8                                     # names of one browser: it has one for each of its networks


def available() -> bool:
    return all(Gst.ElementFactory.find(name) for name in ("webrtcbin", "nicesrc", "dtlssrtpdec", "sctpenc"))


class Peer:
    def __init__(self, signal, message, opened, closed, stun: tuple | None = STUN):
        """signal(fields): an `rtc` message for the app, which goes over the socket. message(dict) from the app,
        opened(), closed(): the channel for the pictures. All on the main loop."""
        self._signal, self._message, self._opened, self._closed = signal, message, opened, closed
        self._channels: dict = {}
        self._number = self._lookups = 0
        self._stun, self._offer = stun, None
        self.open = self._over = False
        self._pipe = Gst.Pipeline.new(None)
        self._bin = Gst.ElementFactory.make("webrtcbin", None)
        self._bin.set_property("bundle-policy", GstWebRTC.WebRTCBundlePolicy.MAX_BUNDLE)
        prepare(self._bin)
        self._bin.connect("on-ice-candidate", lambda _, mline, candidate: soon(
            self._tell, {"mline": mline, "candidate": candidate}))
        self._bin.connect("on-data-channel", lambda _, channel: self._channel(channel))
        self._pipe.add(self._bin)
        self._pipe.set_state(Gst.State.PLAYING)
        later(IN_TIME, self._late)

    # ---- from the app

    def offer(self, sdp) -> bool:
        if not isinstance(sdp, str) or len(sdp) > LONGEST or not sdp.isascii():
            return False
        lines = sdp.splitlines(keepends=True)
        given = [line for line in lines if line.startswith("a=candidate:")]
        result, message = GstSdp.SDPMessage.new_from_text("".join(line for line in lines if line not in given))
        if result != GstSdp.SDPResult.OK or not message.medias_len():
            return False
        self._offer = GstWebRTC.WebRTCSessionDescription.new(GstWebRTC.WebRTCSDPType.OFFER, message)
        if self._stun:
            threading.Thread(target=self._find_stun, daemon=True).start()
            later(STUN_IN, self._take)
        else:
            self._take()
        for line in given:
            self.candidate(0, line[2:].strip())                 # bundled: there is only the first
        return True

    def _find_stun(self) -> None:
        address = number_of(self._stun[0])
        soon(self._take, address and (f"[{address}]" if ":" in address else address))

    def _take(self, stun: str | None = None) -> None:
        """Takes the offer, once: with the address of the server, or without it when nobody can tell it in time."""
        offer, self._offer = self._offer, None
        if self._over or offer is None:
            return
        if stun:
            self._bin.set_property("stun-server", f"stun://{stun}:{self._stun[1]}")
        self._bin.emit("set-remote-description", offer, Gst.Promise.new_with_change_func(self._heard, None))

    def candidate(self, mline, text) -> None:
        """GStreamer 1.20 looks a name up in the thread that also sends our addresses, and one that nobody knows holds it
        longer than IN_TIME. So only numbers reach it. `….local`, as browsers hide theirs, is looked up beside it; any
        other name is nobody's address and a stranger's way to have the PC ask for it. TCP: see `ice.prepare`."""
        if self._over or type(mline) is not int or not 0 <= mline < 8 or not isinstance(text, str) or len(text) >= 1000:
            return
        fields = text.split() if text.isascii() else []
        if "".join(fields[2:3]).lower() != "udp":
            return
        if numbered(fields):
            self._add(mline, text)
        elif len(fields) > 4 and fields[4].endswith(".local") and self._lookups < LOOKUPS:
            self._lookups += 1
            threading.Thread(target=self._look_up, args=(mline, fields), daemon=True).start()

    def _look_up(self, mline: int, fields: list[str]) -> None:
        if address := number_of(fields[4]):
            soon(self._add, mline, " ".join(fields[:4] + [address] + fields[5:]))

    def _add(self, mline: int, text: str) -> None:
        if not self._over:
            self._bin.emit("add-ice-candidate", mline, text)

    def _tell(self, fields: dict) -> None:
        """An address or an answer of a path that was given up must not reach the offer that came after it."""
        if not self._over:
            self._signal(fields)

    # ---- the answer, in threads of GStreamer, while `close` may take the pipeline away

    def _heard(self, _promise, *_) -> None:
        if pc := self._bin:
            pc.emit("create-answer", None, Gst.Promise.new_with_change_func(self._answer, None))

    def _answer(self, promise, *_) -> None:
        reply, pc = promise.get_reply(), self._bin
        answer = reply and reply.get_value("answer")
        if answer and pc:
            pc.emit("set-local-description", answer, Gst.Promise.new())
            soon(self._tell, {"type": "answer", "sdp": answer.sdp.as_text()})

    # ---- the channels

    def _channel(self, channel) -> None:
        """In a thread of GStreamer, and not later: the first message comes right behind it."""
        name = channel.get_property("label")
        if self._over or name not in ("video", "ctl", "move") or name in self._channels:
            return
        self._channels[name] = channel
        if name == "video":
            channel.connect("on-open", lambda *_: soon(self._ready))
        else:
            channel.connect("on-message-string", lambda _, text: soon(self._text, text))
        channel.connect("on-close", lambda *_: soon(self._gone, name))
        channel.connect("on-error", lambda *_: soon(self._gone, name))
        if name == "video" and channel.get_property("ready-state") == OPEN:
            soon(self._ready)

    def _ready(self) -> None:
        if not self.open and not self._over:
            self.open = True
            self._opened()

    def _late(self) -> None:
        if not self.open and not self._over:
            self.close()

    def _gone(self, name: str) -> None:
        """Without the pictures or without the messages it is over (contracts 14.3): a message would still go out on
        `ctl` while nobody listens there. `move` carries only positions, which `ctl` can carry too."""
        if name == "move":
            self._channels.pop(name, None)
        else:
            self.close()

    def _text(self, text: str) -> None:
        if self._over or text is None:
            return
        try:
            message = json.loads(text)
        except (ValueError, RecursionError):
            return
        if isinstance(message, dict):
            self._message(message)

    def _usable(self, name: str):
        channel = self._channels.get(name)
        return channel if channel is not None and channel.get_property("ready-state") == OPEN else None

    def media(self, data: bytes, droppable: bool = False) -> None:
        channel = self._usable("video")
        if channel is None or droppable and channel.get_property("buffered-amount") > STALE:
            return
        self._number += 1
        for part in parts(self._number, data):
            channel.emit("send-data", GLib.Bytes.new(part))

    def say(self, message: dict) -> bool:
        """False when the message has to take the socket."""
        channel, text = self._usable("ctl"), json.dumps(message, separators=(",", ":"))
        if channel is None or len(text) > LARGEST:
            return False
        channel.emit("send-string", text)
        return True

    def close(self) -> None:
        self._over, was_open, self.open = True, self.open, False
        self._channels.clear()
        if self._pipe:
            self._pipe.set_state(Gst.State.NULL)
        self._pipe = self._bin = None           # its signals hold us and we hold it: else both stay, with every socket
        if was_open:
            self._closed()
