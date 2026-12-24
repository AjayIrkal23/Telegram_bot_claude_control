"""The direct path to the browser (contracts 14.3): it offers, we answer. Pictures go over the channel `video`, messages
over `ctl` and `move`. Loaded only when a viewer offers it; without its three packages everything else still works."""
import json

import gi

gi.require_version("Gst", "1.0")
gi.require_version("GstSdp", "1.0")
gi.require_version("GstWebRTC", "1.0")
from gi.repository import GLib, Gst, GstSdp, GstWebRTC  # noqa: E402

from .frames import parts  # noqa: E402
from .loop import later, soon  # noqa: E402

STUN = "stun://stun.cloudflare.com:3478"
OPEN = GstWebRTC.WebRTCDataChannelState.OPEN
IN_TIME = 4                                     # seconds; the app goes on over the socket after as many
LONGEST = 100_000                               # characters of an offer
STALE = 200_000                                 # bytes that wait: sound on top of them would come too late


def available() -> bool:
    return all(Gst.ElementFactory.find(name) for name in ("webrtcbin", "nicesrc", "dtlssrtpdec", "sctpenc"))


class Peer:
    def __init__(self, signal, message, opened, closed, stun: str | None = STUN):
        """signal(fields): an `rtc` message for the app, which goes over the socket. message(dict) from the app,
        opened(), closed(): the channel for the pictures. All on the main loop."""
        self._signal, self._message, self._opened, self._closed = signal, message, opened, closed
        self._channels: dict = {}
        self._number = 0
        self.open = self._over = False
        self._pipe = Gst.Pipeline.new(None)
        self._bin = Gst.ElementFactory.make("webrtcbin", None)
        self._bin.set_property("bundle-policy", GstWebRTC.WebRTCBundlePolicy.MAX_BUNDLE)
        if stun:
            self._bin.set_property("stun-server", stun)
        self._bin.connect("on-ice-candidate", lambda _, mline, candidate: soon(
            self._signal, {"mline": mline, "candidate": candidate}))
        self._bin.connect("on-data-channel", lambda _, channel: self._channel(channel))
        self._pipe.add(self._bin)
        self._pipe.set_state(Gst.State.PLAYING)
        later(IN_TIME, self._late)

    # ---- from the app

    def offer(self, sdp) -> bool:
        if not isinstance(sdp, str) or len(sdp) > LONGEST:
            return False
        result, message = GstSdp.SDPMessage.new_from_text(sdp)
        if result != GstSdp.SDPResult.OK or not message.medias_len():
            return False
        offer = GstWebRTC.WebRTCSessionDescription.new(GstWebRTC.WebRTCSDPType.OFFER, message)
        self._bin.emit("set-remote-description", offer, Gst.Promise.new_with_change_func(self._heard, None))
        return True

    def candidate(self, mline, text) -> None:
        if type(mline) is int and 0 <= mline < 8 and isinstance(text, str) and 0 < len(text) < 1000:
            self._bin.emit("add-ice-candidate", mline, text)

    # ---- the answer, in threads of GStreamer

    def _heard(self, _promise, *_) -> None:
        self._bin.emit("create-answer", None, Gst.Promise.new_with_change_func(self._answer, None))

    def _answer(self, promise, *_) -> None:
        reply = promise.get_reply()
        answer = reply and reply.get_value("answer")
        if answer:
            self._bin.emit("set-local-description", answer, Gst.Promise.new())
            soon(self._signal, {"type": "answer", "sdp": answer.sdp.as_text()})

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
        self._channels.pop(name, None)
        if name == "video" and self.open:
            self.open = False
            self._closed()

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
        channel = self._usable("ctl")
        if channel is None:
            return False
        channel.emit("send-string", json.dumps(message, separators=(",", ":")))
        return True

    def close(self) -> None:
        self._over, was_open, self.open = True, self.open, False
        self._channels.clear()
        self._pipe.set_state(Gst.State.NULL)
        if was_open:
            self._closed()
