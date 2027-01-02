"""One viewer of one monitor: joins picture, input, sound and the two paths, and obeys what the app says, the same way
from both paths (contracts 14.4)."""
import time
import traceback

import gi

gi.require_version("Gst", "1.0")
from gi.repository import GLib, Gst  # noqa: E402

from . import frames  # noqa: E402
from .desktop import Desktop, Gone  # noqa: E402
from .encode import encoders  # noqa: E402
from .input import KINDS, Gate  # noqa: E402
from .loop import every, later, tried  # noqa: E402
from .paths import Paths  # noqa: E402
from .presence import People  # noqa: E402
from .sound import Sound  # noqa: E402
from .stamp import Stamp, Watching  # noqa: E402
from .video import Video  # noqa: E402

LIMITS = {"maxw": (320, 3840), "fps": (1, 30), "kbit": (200, 12000)}
RESTARTS, WITHIN = 6, 20                        # a layout that does not come to rest: so often in so many seconds
AGAIN = 0.5                                     # seconds until the next look at a layout that is changing


class Watch:
    def __init__(self, config: dict, out, keeper, end):
        """out: frames.Out; end(): everything is over, let go and exit."""
        self._config, self._out, self._end = config, out, end
        self._began = time.monotonic()
        self._desktop = Desktop()
        self._stamp = Stamp(GLib.get_user_runtime_dir())
        self._paths = Paths(out, bool(config.get("rtc")), self.hear, self._other_path)
        self.say = self._paths.say
        self._paused = self._over = self._listening = False
        self._watching: Watching | None = None     # held while a notice says that somebody watches
        self._sounds, self._restarts = 0, []
        wants = {name: self._within(name, config.get(name), high) for name, (_, high) in LIMITS.items()}
        about = (self._desktop, config["monitor"], wants["fps"], self._picture, self._changed, self.closed)
        if config["backend"] == "x11":
            from .x11 import Screen
            self._screen = Screen(*about, self.say, keeper, lambda: (self.closed("logout"), out.close(0.5)),
                                  self._stamp.put)
        else:
            from .mutter import Screen
            self._screen = Screen(*about, config.get("captured"), lambda: out.say({"t": "freed"}, frames.AGENT),
                                  self._stamp.put)
        self._video = Video(encoders, self._after, time.monotonic, self._media, self.say, wants | {
            "codecs": [str(one) for one in config.get("codecs") or []],
            "about": {"monitor": config["monitor"], "cursor": self._screen.cursor}}, self.closed)
        self._sound = Sound(self._packet, self._heard, self._no_sound)
        self.gate = Gate(self._screen.hands, self.say, time.monotonic, bool(config.get("view_only")),
                         bool(config.get("hold")))

    def start(self) -> None:
        every(0.1, self.gate.silent)            # first: what follows may fail half way, with something held
        every(0.5, lambda: self._paths.look(self._video.flow.waits))
        self.gate.tell()
        try:
            self._screen.start()
            self._desktop.keep_awake(True)
            if self._config.get("notice"):
                self._watching = Watching(GLib.get_user_runtime_dir(), self._config["monitor"])
                self._desktop.notice(f"Somebody is watching this screen ({self._config['monitor']}).")
            if self._config.get("notice") or self._config.get("view_only"):
                self._people = People(self._desktop, self._stamp, self._config["backend"] == "x11", self.gate.local,
                                      self.say)
            if self._config.get("audio"):
                self._audio({"on": True})
        except Gone as gone:
            self.closed(str(gone))
        except Exception:                       # else a viewer would wait for ever for a picture that does not come
            traceback.print_exc()
            self.closed("stopped")

    def let_go(self) -> None:
        """The last thing that happens, also when the agent only takes the pipes away."""
        self._over = True
        tried(self.gate.release)
        tried(self._screen.hands.flush)
        if self._watching and self._watching.last():
            self._desktop.notice(f"Nobody is watching this screen any more ({self._config['monitor']}).")
        tried(self._screen.stop)
        self._desktop.keep_awake(False)
        if hasattr(self._screen.hands, "end"):
            tried(self._screen.hands.end)

    # ---- out

    def _media(self, kind: int, key: bool, seq: int, ms: int, data: bytes) -> None:
        self._paths.media(kind, frames.media(kind, key, seq, ms, data))

    def _other_path(self) -> None:
        """What was on its way there is lost, so everything that still counts is said again. The release of a key may be
        among it."""
        if not self._over:
            self.gate.release()
            self._video.another_path()
            self.gate.tell(again=True)
            self._screen.tell_again()

    def closed(self, reason: str) -> None:
        if not self._over:
            self._over = True
            self.say({"t": "closed", "reason": reason})     # first: on a server that is gone, letting go fails
            tried(self.gate.release)
            self._end()

    # ---- in

    def hear(self, message: dict, from_agent: bool = False) -> None:
        kind = message.get("t")
        if self._over:
            return
        if kind == "hold":                      # only the agent knows Face Guard, so only it may say this
            if from_agent:
                self.gate.hold(bool(message.get("on")))
            return
        self.gate.alive()
        if kind in KINDS:
            if not self._paused:
                self.gate.take_in(message)      # which asks itself who may
        elif kind in self._ORDERS:
            self._ORDERS[kind](self, message)

    def _within(self, name: str, value, otherwise: int) -> int:
        low, high = LIMITS[name]
        fine = isinstance(value, (int, float)) and not isinstance(value, bool) and value == value
        return int(min(high, max(low, value))) if fine else otherwise

    def _rate(self, message: dict) -> None:
        now = {"maxw": self._video.maxw, "fps": self._video.flow.fps, "kbit": self._video.flow.asked}
        wants = {name: self._within(name, message.get(name), old) for name, old in now.items()}
        self._video.rate(**wants)
        if wants["fps"] > self._screen.fps:     # it was opened for less, as in the view of all monitors
            self._screen.fps = wants["fps"]
            if not self._paused:
                self._changed()

    def _pause(self, _message: dict) -> None:
        if self._paused:
            return
        self._paused = True
        self.gate.release()
        self._video.pause()
        self._screen.stop()
        self._sound.stop()
        self._desktop.keep_awake(False)
        self._out.say({"t": "pause"}, frames.AGENT)

    def _resume(self, _message: dict) -> None:
        if not self._paused:
            return
        self._paused = False
        self._restarts.clear()
        self._desktop.keep_awake(True)
        self._out.say({"t": "resume"}, frames.AGENT)
        if self._listening and not self._sound.start():
            self._no_sound()
        self._changed()

    def _audio(self, message: dict) -> None:
        self._listening = bool(message.get("on"))
        if not self._listening:
            self._sound.stop()
        elif not self._paused and not self._sound.start():      # during a pause it starts with the resume
            self._no_sound()

    def _no_sound(self) -> None:
        self._listening = False
        self.say({"t": "error", "code": "no_sound", "msg": "This PC has no sound output to listen to."})

    def _heard(self, on: bool) -> None:
        self._out.say({"t": "audio", "on": on}, frames.AGENT)

    def _packet(self, data: bytes) -> None:
        self._sounds += 1
        self._media(frames.AUDIO, True, self._sounds, int((time.monotonic() - self._began) * 1000), data)

    # ---- the picture

    def _picture(self, raw) -> None:
        if not self._paused and not self._over:
            self._video.picture(raw)

    def _after(self, seconds: float, call) -> None:
        later(seconds, lambda: self._over or call())

    def _changed(self, tries: int = 6) -> None:
        """The monitor has another place or size, or there was a pause. The viewer stays; only the capture starts
        anew."""
        if self._over or self._paused:
            return
        now = time.monotonic()
        self._restarts = [one for one in self._restarts if now - one < WITHIN] + [now]
        self.gate.release()
        self._video.pause()
        self._screen.stop()
        if len(self._restarts) > RESTARTS:
            self.closed("monitor_gone")
            return
        try:
            self._screen.start()
        except Gone as gone:
            if str(gone) == "monitor_gone" and tries:
                self._restarts.pop()
                self._after(AGAIN, lambda: self._changed(tries - 1))
            else:
                self.closed(str(gone))
        except Exception:
            traceback.print_exc()
            self.closed("stopped")

    _ORDERS = {"ack": lambda self, message: self._video.ack(message.get("seq")),
               "keyframe": lambda self, _: self._video.key(), "rate": _rate, "pause": _pause, "resume": _resume,
               "release": lambda self, _: self.gate.release(), "take_control": lambda self, _: self.gate.take(),
               "give_control": lambda self, _: self.gate.give(), "audio": _audio, "ping": lambda *_: None,
               "rtc": lambda self, message: self._paths.rtc(message)}


def prepare() -> None:
    Gst.init(None)
