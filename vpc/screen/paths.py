"""The two ways to the app: through the agent and its socket, which is always there, and the direct one (contracts
14.3), which the app offers and which may break at any time."""
from . import frames

ON_THE_SOCKET = ("rtc", "path", "error", "closed")      # about the direct path itself, or it may be gone already
DEAD = 2.5                                      # seconds without an answer to a picture: a phone that left the Wi-Fi


class Paths:
    def __init__(self, out, offered: bool, hear, changed):
        """out: frames.Out to the agent; offered: whether the app may ask for the direct path; hear(message): what the
        app says on it; changed(): what comes now takes the other way."""
        self._out, self._offered, self._hear, self._changed = out, offered, hear, changed
        self._peer = None

    def say(self, message: dict) -> None:
        if message["t"] in ON_THE_SOCKET or not (self._peer and self._peer.say(message)):
            self._out.say(message)

    def media(self, kind: int, data: bytes) -> None:
        if self._peer and self._peer.open:
            self._peer.media(data, droppable=kind == frames.AUDIO)
        else:
            self._out.put(kind, data)

    def rtc(self, message: dict) -> None:
        if message.get("type") != "offer":
            if self._peer:
                self._peer.candidate(message.get("mline"), message.get("candidate"))
            return
        self.close()
        if not (self._offered and self._open(message.get("sdp"))):
            self.close()
            self.say({"t": "error", "code": "no_rtc", "msg": "This PC has no direct path."})

    def _open(self, sdp) -> bool:
        try:
            from . import rtc
        except (ImportError, ValueError):       # ValueError: gi has no such namespace
            return False
        if not rtc.available():
            return False
        self._peer = rtc.Peer(lambda fields: self.say({"t": "rtc", **fields}), self._hear,
                              lambda: self._now("direct"), lambda: self._now("relay"))
        return self._peer.offer(sdp)

    def _now(self, via: str) -> None:
        self.say({"t": "path", "via": via})
        self._changed()

    def look(self, waits: float) -> None:
        """waits: seconds since the oldest picture that nobody has acknowledged. WebRTC itself takes half a minute to
        notice that the other end is gone; so long the picture would stand still, with the socket beside it."""
        if self._peer and self._peer.open and waits > DEAD:
            self.close()

    def close(self) -> None:
        peer, self._peer = self._peer, None
        if peer:
            peer.close()
