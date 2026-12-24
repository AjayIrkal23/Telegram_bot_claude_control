"""What the child asks the desktop session over D-Bus: is it locked, keep it awake, show a notice, which monitors there
are. Works without any of it (another desktop, a bare X server): then nothing is locked and nothing is told."""
import gi

gi.require_version("Gio", "2.0")
from gi.repository import Gio, GLib  # noqa: E402

from .monitors import from_mutter, refresh  # noqa: E402

SAVER = ("org.gnome.ScreenSaver", "/org/gnome/ScreenSaver", "org.gnome.ScreenSaver")
SESSION = ("org.gnome.SessionManager", "/org/gnome/SessionManager", "org.gnome.SessionManager")
DISPLAYS = ("org.gnome.Mutter.DisplayConfig", "/org/gnome/Mutter/DisplayConfig", "org.gnome.Mutter.DisplayConfig")
IDLE = ("org.gnome.Mutter.IdleMonitor", "/org/gnome/Mutter/IdleMonitor/Core", "org.gnome.Mutter.IdleMonitor")
NOTES = ("org.freedesktop.Notifications", "/org/freedesktop/Notifications", "org.freedesktop.Notifications")
BUS = ("org.freedesktop.DBus", "/org/freedesktop/DBus", "org.freedesktop.DBus")
NAME = "Docketrun Assist"
SLEEP_AND_IDLE = 4 | 8
SETTLE = 0.4                                    # seconds until a changed layout stands still


class Gone(Exception):
    """There is no picture; the reason as in `closed` (contracts 14.1)."""


class Desktop:
    def __init__(self):
        try:
            self.bus = Gio.bus_get_sync(Gio.BusType.SESSION, None)
            self.bus.set_exit_on_close(False)
        except GLib.Error:
            self.bus = None
        self._awake: int | None = None

    def ask(self, where: tuple, method: str, args: GLib.Variant | None = None, wait: int = 3000):
        """The answer as Python values, None when nobody answers. Starts no program that does not run."""
        if self.bus is None:
            return None
        try:
            return self.bus.call_sync(*where, method, args, None, Gio.DBusCallFlags.NO_AUTO_START, wait, None).unpack()
        except GLib.Error:
            return None

    def listen(self, where: tuple, signal: str, heard) -> None:
        if self.bus is not None:
            self.bus.signal_subscribe(where[0], where[2], signal, where[1], None, Gio.DBusSignalFlags.NONE,
                                      lambda *got: heard(*got[5].unpack()))

    def there(self, name: str) -> bool:
        return bool((self.ask(BUS, "NameHasOwner", GLib.Variant("(s)", (name,))) or (False,))[0])

    # ---- locked

    def locked(self) -> bool:
        return bool((self.ask(SAVER, "GetActive") or (False,))[0])

    def on_lock(self, heard) -> None:
        self.listen(SAVER, "ActiveChanged", heard)

    # ---- awake

    def keep_awake(self, on: bool) -> None:
        """No sleep and no dark screen while somebody watches. The desktop takes it back itself when we are gone."""
        if on and self._awake is None:
            args = GLib.Variant("(susu)", (NAME, 0, "Somebody watches this screen", SLEEP_AND_IDLE))
            self._awake = (self.ask(SESSION, "Inhibit", args) or (None,))[0]
        elif not on and self._awake is not None:
            cookie, self._awake = self._awake, None
            self.ask(SESSION, "Uninhibit", GLib.Variant("(u)", (cookie,)))

    # ---- told

    def notice(self, text: str) -> None:
        self.ask(NOTES, "Notify", GLib.Variant("(susssasa{sv}i)", (
            NAME, 0, "preferences-desktop-remote-desktop", NAME, text, [], {"urgency": GLib.Variant("y", 1)}, 8000)))

    # ---- monitors and people

    def monitors(self) -> list[dict] | None:
        state = self.ask(DISPLAYS, "GetCurrentState")
        return from_mutter(state) if state else None

    def refresh(self, monitor: str) -> int:
        state = self.ask(DISPLAYS, "GetCurrentState")
        return refresh(state, monitor) if state else 30

    def on_monitors(self, heard) -> None:
        self.listen(DISPLAYS, "MonitorsChanged", heard)

    def idle(self) -> float | None:
        """Seconds since the last key or movement, ours included."""
        found = self.ask(IDLE, "GetIdletime")
        return found[0] / 1000 if found else None

    def shortcut(self, schema: str, key: str) -> list[str]:
        """The keys of a shortcut of GNOME, none where this version has no such shortcut."""
        source = Gio.SettingsSchemaSource.get_default()
        found = source and source.lookup(schema, True)
        return list(Gio.Settings.new(schema).get_strv(key)) if found and found.has_key(key) else []
