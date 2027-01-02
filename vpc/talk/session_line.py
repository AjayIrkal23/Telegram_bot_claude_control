"""The two ways of the voice (SPEC talk 5.2): the socket, through the agent, and the direct line that the app offers and
that may break at any time. Text always takes the socket."""
from ..screen import frames
from .wire import Bucket, Newer, Sender


class Lines:
    def __init__(self, out, offered: bool, rate, voice):
        """out: frames.Out to the agent; offered: whether the app may ask for the direct line; rate(kbit) sets the
        encoder; voice(data, "direct") for what the app sends on the direct line."""
        self._out, self._offered, self._voice = out, offered, voice
        self._line = None
        self.sender = Sender(self._relay, self._toss, rate)
        self.newer = Newer()
        self.played = Bucket()              # asked only for what would be played, so that `newer` counts all

    def _relay(self, message: bytes) -> bool:
        self._out.put(frames.AUDIO, message)        # the agent drops them when its socket is full
        return True

    def _toss(self, message: bytes) -> bool:
        return bool(self._line and self._line.toss(message))

    def rtc(self, message: dict) -> None:
        if message.get("type") != "offer":
            if self._line:
                self._line.candidate(message.get("mline"), message.get("candidate"))
            return
        self.close()
        if not (self._offered and self._open(message.get("sdp"))):
            self.close()
            self._out.say({"t": "error", "code": "no_rtc", "msg": "This PC has no direct line."})

    def _open(self, sdp) -> bool:
        try:
            from . import line
        except (ImportError, ValueError):           # ValueError: gi has no such namespace
            return False
        if not line.available():
            return False
        self._line = line.Voice(lambda fields: self._out.say({"t": "rtc", **fields}),
                                lambda data: self._voice(data, "direct"),
                                lambda: self._is_open(True), lambda: self._is_open(False))
        return self._line.offer(sdp)

    def _is_open(self, open_: bool) -> None:
        self.sender.direct_open = open_

    def close(self) -> None:
        line, self._line = self._line, None
        if line:
            line.close()
        self._is_open(False)
