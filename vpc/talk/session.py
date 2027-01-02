"""One conversation (SPEC talk 5.4, 5.5): its phases, and when the microphone may be open. `_refresh` is the one place
that opens it. Everything happens on the main loop."""
import time

from ..screen import frames
from ..screen.desktop import NAME, SESSION, SLEEP_AND_IDLE
from ..screen.loop import GLib, every, later, tried
from . import tone
from .chain import Chain
from .notice import Notice
from .session_line import Lines

SILENT = 3                  # seconds without a sign of life: the microphone closes
LOST = 30                   # and the line ends
PAUSED = 60
TONE_IN = 5                 # the tone has ended by then, or the microphone stays closed
NOTICE_IN = 10              # the notice is back by then, or it is over
TICK = 0.25


def _now() -> float:
    """Goes on while the PC sleeps, as the clock of vpc-root does: after sleep the times above have passed."""
    return time.clock_gettime(time.CLOCK_BOOTTIME)


class Session:
    def __init__(self, config: dict, out, desktop, end):
        """out: frames.Out; end(): everything is over, let go and exit."""
        self._out, self._desktop, self._end = out, desktop, end
        self._speaker, self._muted = config["speaker"], bool(config.get("muted"))
        self._mic_off = self._toned = self._asked = self._over = False       # toned: since the last opening
        self._phase, self._since, self._said = "ringing", None, None
        self._stop_tone = self._awake = None
        self._turn = 0                     # of the tone: what was asked for before counts no more
        self._down = None                   # since when the notice is not there
        self._at = self._tried = self._paused_at = _now()                   # _at: the last sign of life
        self._chain = Chain(config["mic"], config["speaker"], lambda packet: self._lines.sender.put(packet),
                            self.close)
        self._lines = Lines(out, bool(config.get("rtc")), self._chain.rate, self.voice)
        self._notice = Notice(desktop, config["name"], self._pressed, self._names, self._refresh,
                              lambda number: out.say({"t": "notice", "id": number}, frames.AGENT))

    def start(self) -> None:
        # not `keep_awake`: its reason says that somebody watches the screen
        self._awake = self._desktop.ask(SESSION, "Inhibit", GLib.Variant("(susu)", (
            NAME, 0, "Somebody talks with this room", SLEEP_AND_IDLE)))
        self._notice.show(self._phase, self._room())
        if not self._notice.up:
            return self.close("no_notice")
        self._chain.start()
        every(TICK, self._watch)
        every(1, self._report)
        self._ring()

    def close(self, reason: str) -> None:
        if not self._over:
            self._over = True
            self._chain.listen(False)       # first the microphone
            self._out.say({"t": "closed", "reason": reason})
            self._end()

    def let_go(self) -> None:
        """The last thing that happens, also when the agent only takes the pipes away."""
        self._over = True
        for step in (self._chain.close, self._hush, self._lines.close, self._notice.close):
            tried(step)
        if self._awake:
            self._desktop.ask(SESSION, "Uninhibit", GLib.Variant("(u)", self._awake))

    # ---- the phases

    def _room(self) -> str:
        """Whether he hears the room, and why not; the first that holds."""
        if not self._notice.seen():
            return "unseen"
        if self._muted:
            return "muted"
        return "mic_off" if self._mic_off else "on"

    def _refresh(self) -> None:
        """After every change: the microphone, the notice and what the app is told."""
        if self._over:
            return
        room = self._room()
        if self._phase == "open":
            if room != "on":                                # also "muted": its button can be pressed from afar,
                self._toned = False                         # through the live screen
            elif not self._toned:
                return self._ring()                         # a new opening: the tone rings again
        listens = self._phase == "open" and room == "on"
        if not listens:
            self._chain.listen(False)
        self._tried = _now()
        self._notice.show(self._phase, room)                # may wait seconds for the desktop
        if not self._notice.up:
            if self._down is None:
                self._lose_notice()
        elif self._down is not None:
            self._down = None
            if self._phase == "ringing":
                self._ask_tone()
        if listens and self._down is None and not self._over:
            self._chain.listen(True)
        self._tell()

    def _lose_notice(self) -> None:
        self._chain.listen(False)
        if self._down is None:
            self._down = _now()
        self._toned = False
        self._hush()
        if self._phase == "open":
            self._phase = "ringing"                         # a paused or waiting line stays what it is

    def _names(self, back: bool) -> None:
        if back:
            self._refresh()
        else:
            self._lose_notice()
            self._tell()

    def _ring(self) -> None:
        self._hush()
        self._phase, self._toned = "ringing", False
        self._refresh()
        if not (self._over or self._asked or self._down is not None):
            self._ask_tone()

    def _ask_tone(self) -> None:
        """The agent gets the loudspeaker ready and answers; then the tone rings."""
        self._hush()
        self._asked, turn = True, self._turn
        self._out.say({"t": "tone"}, frames.AGENT)
        later(TONE_IN, lambda: turn == self._turn and self.close("no_tone"))

    def _hush(self) -> None:
        """Gives up the tone that was asked for or that rings."""
        self._turn += 1
        self._asked = False
        if self._stop_tone:
            stop, self._stop_tone = self._stop_tone, None
            stop()

    def _rung(self, turn: int, good: bool) -> None:
        if turn != self._turn or self._over:
            return
        self._hush()
        if not good:
            return self.close("no_tone")
        self._phase, self._toned = "open", True
        self._since = self._since or int(time.time())
        self._refresh()

    def _interrupt(self, phase: str) -> None:
        self._hush()
        self._phase, self._toned = phase, False
        self._paused_at = _now()
        self._refresh()
        self._chain.silence()                               # forgets what waits to be played

    def _watch(self) -> bool:
        now = _now()
        if self._phase in ("ringing", "open") and now - self._at >= SILENT:
            self._interrupt("waiting")
        if self._phase == "waiting" and now - self._at >= LOST:
            self.close("lost")
        elif self._phase == "paused" and now - self._paused_at >= PAUSED:
            self.close("paused")
        elif self._down is not None:
            if now - self._down >= NOTICE_IN:
                self.close("no_notice")
            elif now - self._tried >= 1:
                self._refresh()
        return not self._over

    # ---- in: the app, its voice, the agent, the buttons of the notice

    def app(self, message: dict) -> None:
        if self._over:
            return
        kind, self._at = message.get("t"), _now()
        if kind == "end":
            return self.close("ended")
        if kind == "pause":
            return None if self._phase == "paused" else self._interrupt("paused")
        if self._phase == "waiting" or self._phase == "paused" and kind == "resume":
            self._ring()
        if kind == "heard":
            self._lines.sender.heard(message)
            self._tell()
        elif kind == "rtc":
            self._lines.rtc(message)

    def voice(self, data: bytes, via: str = "relay") -> None:
        if self._over:
            return
        self._at = _now()
        if self._phase == "waiting":
            self._ring()
        for number, packet in self._lines.newer.take(data, via):    # counted in every phase
            if self._phase == "open" and self._lines.played.take(self._at):
                self._chain.play(number, packet)

    def agent(self, message: dict) -> None:
        if self._over:
            return
        if message.get("t") == "tone" and self._asked:
            self._asked, turn = False, self._turn
            self._stop_tone = tone.ring(self._speaker, lambda good: self._rung(turn, good))
        elif message.get("t") == "mic":
            self._mic_off = bool(message.get("muted"))
            self._refresh()

    def _pressed(self, action: str) -> None:
        if self._over:
            return
        if action == "end":
            self._out.say({"t": "muted", "on": True}, frames.AGENT)
            self.close("ended_here")
        elif action in ("mute", "unmute") and self._muted != (action == "mute"):
            self._muted = action == "mute"
            self._out.say({"t": "muted", "on": self._muted}, frames.AGENT)
            self._refresh()

    # ---- out

    def _tell(self) -> None:
        state = {"t": "state", "phase": self._phase, "room": self._room(), "weak": self._lines.sender.weak,
                 "since": self._since}
        if state != self._said:
            self._said = state
            self._out.say(state)

    def _report(self) -> bool:
        self._out.say({"t": "heard", **self._lines.newer.heard()})
        return not self._over
