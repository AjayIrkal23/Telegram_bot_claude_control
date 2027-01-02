"""A monitor of GNOME on Wayland, seen and controlled through Mutter's own interface (ui-screen.md 5; GNOME 42 to 50).
Mutter answers only whoever made the session, so one connection makes it, uses it and ends it."""
import collections

import gi

gi.require_version("Gst", "1.0")
from gi.repository import Gio, GLib, Gst  # noqa: E402

from .desktop import BUS, SETTLE, Gone  # noqa: E402
from .encode import Raw  # noqa: E402
from .loop import later, note, soon  # noqa: E402
from .mutter_input import Hands  # noqa: E402

REMOTE, CAST = "org.gnome.Mutter.RemoteDesktop", "org.gnome.Mutter.ScreenCast"
CAPTURE = "org.gnome.Mutter.InputCapture"
PATHS = {REMOTE: "/org/gnome/Mutter/RemoteDesktop", CAST: "/org/gnome/Mutter/ScreenCast"}
POINTER_IN_PICTURE = 1                          # as metadata (2) it costs a whole core of gnome-shell
PATIENCE = 8                                    # seconds until the first picture


class Screen:
    """One monitor. picture(raw) comes on the main loop; changed() when the layout is another one, ended(reason) when
    there is nothing left to see."""
    cursor = "frame"

    def __init__(self, desktop, monitor: str, fps: int, picture, changed, ended, captured: bool | None, freed, put):
        """captured, freed, put: see mutter_input.Hands."""
        self._desktop, self._bus, self.monitor, self.fps = desktop, desktop.bus, monitor, fps
        self._picture, self._changed, self._ended = picture, changed, ended
        self._remote = self._stream = self._pipe = None
        self._place = None
        self._signals: list[int] = []
        self._turn = 0                          # counts the sessions, so that a word about an old one is not heard
        # (session, picture) that waits for the main loop; a deque, because GStreamer's thread writes it
        self._newest: collections.deque = collections.deque(maxlen=1)
        self._seen = self._moved = 0            # the session of the first picture, and of the last change of the layout
        shortcut = desktop.shortcut("org.gnome.mutter.keybindings", "cancel-input-capture")
        self.hands = Hands(self._bus, "<Super><Shift>Escape" in shortcut, captured, freed, put)
        self._holders: set[str] = set()         # InputCapture sessions that have mouse and keyboard
        if self._bus:
            self._bus.signal_subscribe(CAPTURE, f"{CAPTURE}.Session", None, None, None, 0, self._captured)
            # a shell that dies says nothing, and the PipeWire of 22.04 reports no error of its stream either
            self._bus.signal_subscribe(BUS[0], BUS[2], "NameOwnerChanged", BUS[1], REMOTE, 0,
                                       lambda *_: self._look_again("closed"))
        desktop.on_monitors(lambda *_: self._look_again("monitors"))
        desktop.on_lock(lambda on: on and self._remote and self._ended("locked"))

    def _captured(self, _bus, _sender, path: str, _interface, signal: str, _args) -> None:
        if signal == "Activated":
            self._holders.add(path)
            self.hands.captured = True
        elif signal == "Deactivated" or signal in ("Disabled", "Closed") and path in self._holders:
            self._holders.discard(path)
            self.hands.captured = bool(self._holders)

    # ---- start and stop

    def start(self) -> None:
        """Raises Gone."""
        if self._desktop.locked():
            raise Gone("locked")
        self._place = self._where()
        if self._place is None:
            raise Gone("monitor_gone" if self._desktop.monitors() is not None else "logout")
        self._turn += 1
        try:
            self._open()
        except GLib.Error as error:
            self.stop()
            raise Gone(self._why(error.message)) from error
        mine = self._turn
        later(PATIENCE, lambda: self._first(mine))

    def stop(self) -> None:
        self._turn += 1
        if self._pipe:
            self._pipe.get_bus().remove_signal_watch()
            self._pipe.set_state(Gst.State.NULL)
        for number in self._signals:
            self._bus.signal_unsubscribe(number)
        if self._remote:
            self.hands.session(None, None, None)
            try:
                self._call(REMOTE, self._remote, "Session", "Stop")
            except GLib.Error:                  # Mutter has ended it already
                pass
        self._remote = self._stream = self._pipe = None
        self._newest.clear()
        self._signals = []

    def _open(self) -> None:
        self._remote, = self._call(REMOTE, PATHS[REMOTE], "", "CreateSession")
        number, = self._bus.call_sync(REMOTE, self._remote, "org.freedesktop.DBus.Properties", "Get",
                                      GLib.Variant("(ss)", (f"{REMOTE}.Session", "SessionId")), None, 0, 5000, None)
        cast, = self._call(CAST, PATHS[CAST], "", "CreateSession", GLib.Variant("(a{sv})", ({
            "remote-desktop-session-id": GLib.Variant("s", number), "disable-animations": GLib.Variant("b", True)},)))
        self._stream, = self._call(CAST, cast, "Session", "RecordMonitor", GLib.Variant("(sa{sv})", (
            self.monitor, {"cursor-mode": GLib.Variant("u", POINTER_IN_PICTURE)})))
        mine = self._turn
        self._hear(CAST, self._stream, "Stream", "PipeWireStreamAdded", lambda node: self._capture(mine, node))
        self._hear(REMOTE, self._remote, "Session", "Closed", lambda: self._look_again("closed"))
        self._call(REMOTE, self._remote, "Session", "Start")
        self.hands.session(self._remote, self._stream, (0, 0))

    def _capture(self, mine: int, node: int) -> None:
        if mine != self._turn:
            return
        # A stream that ends must not be joined to the next best source, which would be the webcam: hence the two
        # properties, and BGRx, which no webcam offers. One more a second than wanted: with 30/1 only 23 come.
        self._pipe = Gst.parse_launch(
            f"pipewiresrc path={node} do-timestamp=true "
            'stream-properties="p,node.dont-fallback=true,node.dont-reconnect=true" ! '
            f"video/x-raw,format=BGRx,max-framerate={min(self.fps + 1, self._desktop.refresh(self.monitor))}/1 ! "
            "appsink name=out sync=false emit-signals=true max-buffers=1 drop=true")
        self._pipe.get_by_name("out").connect("new-sample", self._sample, mine)
        bus = self._pipe.get_bus()
        bus.add_signal_watch()
        bus.connect("message::error", lambda _, message: self._broken(mine, message))
        self._pipe.set_state(Gst.State.PLAYING)

    def _broken(self, mine: int, message) -> None:
        if mine == self._turn:                  # else it is a late word of the one before
            note("the picture", message)
            self._look_again("error")

    def _sample(self, out, mine: int) -> Gst.FlowReturn:
        """In a thread of GStreamer."""
        sample = out.emit("pull-sample")
        about = sample.get_caps().get_structure(0)
        size = about.get_value("width"), about.get_value("height")
        buffer = sample.get_buffer()
        if buffer.get_size() >= size[0] * size[1] * 4:          # an empty one only says that the pointer has moved
            self._newest.append((mine, Raw(buffer, size)))  # replaces the one that waits: Mutter wants its buffers back
            soon(self._show)
        return Gst.FlowReturn.OK

    def _show(self) -> None:
        if not self._newest:                    # the call before this one has taken it
            return
        mine, raw = self._newest.popleft()
        if mine == self._turn:
            self.hands.session(self._remote, self._stream, raw.size)
            self._seen = mine
            self._picture(raw)

    def _first(self, mine: int) -> None:
        if mine == self._turn and self._seen != mine:
            self._ended("stopped")

    def tell_again(self) -> None:
        """Everything is in the picture."""

    # ---- what else can happen

    def _look_again(self, what: str) -> None:
        """Something about the session or the layout. Mutter says several things at once and in any order, so wait
        until it is quiet, then look."""
        if self._remote is None:
            return
        mine = self._turn
        self._moved = mine if what == "monitors" else self._moved
        later(SETTLE, lambda: self._judge(mine, what))

    def _judge(self, mine: int, what: str) -> None:
        if mine != self._turn:
            return
        if self._desktop.locked():
            self._ended("locked")
        elif not self._desktop.there(REMOTE):
            self._ended("logout")
        elif (place := self._where()) is None:
            self._ended("monitor_gone")
        elif place != self._place or what == "error" or what == "closed" and self._moved == mine:
            self._changed()                     # GNOME 42 ends the whole session with each change of the layout
        elif what == "closed":                  # somebody at the desk has ended the sharing in the top bar
            self._ended("stopped")

    def _where(self) -> tuple | None:
        """Only place and size: that another monitor is the first one now changes nothing here."""
        rows = self._desktop.monitors() or []
        return next(((row["x"], row["y"], row["w"], row["h"]) for row in rows if row["id"] == self.monitor), None)

    def _why(self, message: str) -> str:
        if "inhibited" in message or self._desktop.locked():
            return "locked"
        return "monitor_gone" if self._desktop.there(REMOTE) else "logout"

    # ---- D-Bus

    def _call(self, name: str, path: str, part: str, method: str, args=None):
        interface = f"{name}.{part}" if part else name
        return self._bus.call_sync(name, path, interface, method, args, None, Gio.DBusCallFlags.NO_AUTO_START, 5000,
                                   None).unpack()

    def _hear(self, name: str, path: str, part: str, signal: str, heard) -> None:
        self._signals.append(self._bus.signal_subscribe(name, f"{name}.{part}", signal, path, None, 0,
                                                        lambda *got: heard(*got[5].unpack())))
