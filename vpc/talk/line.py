"""The direct line of a conversation (SPEC talk 5.2): the screen's WebRTC peer with one data channel, `voice`, in place
of its three. Loaded only when the app offers one."""
from ..screen import rtc
from ..screen.loop import soon

MOST = 4000                             # bytes that may wait: voice on top of them would come too late
available = rtc.available


class Voice(rtc.Peer):
    """rtc.Peer(signal, heard(bytes), opened, closed): everything but the channels is as for the screen."""

    def _channel(self, channel) -> None:
        """In a thread of GStreamer, and not later: the first message comes right behind it."""
        if self._over or channel.get_property("label") != "voice" or self._channels:
            return
        self._channels["voice"] = channel
        channel.connect("on-open", lambda *_: soon(self._ready))
        channel.connect("on-message-data", lambda _, data: data and soon(self._message, data.get_data()))
        channel.connect("on-close", lambda *_: soon(self._gone, "voice"))
        channel.connect("on-error", lambda *_: soon(self._gone, "voice"))
        if channel.get_property("ready-state") == rtc.OPEN:
            soon(self._ready)

    def toss(self, data: bytes) -> bool:
        """False when the message did not go."""
        channel = self._usable("voice")
        if channel is None or channel.get_property("buffered-amount") > MOST:
            return False
        channel.emit("send-data", rtc.GLib.Bytes.new(data))
        return True
