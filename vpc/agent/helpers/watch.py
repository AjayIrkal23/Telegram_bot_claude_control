#!/usr/bin/python3
"""Says what changes at the PC, for as long as a page is open: the GSettings keys it is told to watch, Mutter's monitors,
the signals of the services that rows are read from, apps that are installed or removed and windows that come or go.
Lines of JSON, until stdin ends.

    in   {"seq": 1, "keys": [[schema, key, path|null], …]}          the whole set, each time
    out  {"watching": 1}   {"changed": [schema, key, path]}   {"from": "power"}

A value is not sent from here: the agent reads it where it reads every value."""
import json
import os
import sys
import threading

from gi.repository import Gio, GLib

PROPERTIES = "org.freedesktop.DBus.Properties"
# (bus, service, interface or None for every signal of it, member or None, source)
SIGNALS = [
    ("session", "org.gnome.Mutter.DisplayConfig", "org.gnome.Mutter.DisplayConfig", "MonitorsChanged", "monitors"),
    ("session", "org.gnome.Shell", "org.gnome.Shell.Extensions", "ExtensionStateChanged", "extensions"),
    ("session", "org.gnome.SettingsDaemon.Color", PROPERTIES, "PropertiesChanged", "night"),
    ("session", "org.gnome.OnlineAccounts", None, None, "online"),
    ("session", "org.freedesktop.systemd1", "org.freedesktop.systemd1.Manager", "UnitFilesChanged", "units"),
    ("system", "org.freedesktop.systemd1", "org.freedesktop.systemd1.Manager", "UnitFilesChanged", "units"),
    ("system", "net.hadess.PowerProfiles", PROPERTIES, "PropertiesChanged", "power"),
    ("system", "org.freedesktop.UPower.PowerProfiles", PROPERTIES, "PropertiesChanged", "power"),
    ("system", "org.freedesktop.Accounts", None, None, "accounts"),
    ("system", "org.freedesktop.hostname1", PROPERTIES, "PropertiesChanged", "host"),
    ("system", "org.freedesktop.timedate1", PROPERTIES, "PropertiesChanged", "timedate"),
    ("system", "org.freedesktop.NetworkManager", PROPERTIES, "PropertiesChanged", "network"),
    ("system", "com.ubuntu.WhoopsiePreferences", PROPERTIES, "PropertiesChanged", "report"),
    ("system", "org.freedesktop.ColorManager", None, None, "colour"),
    # our extension, on Wayland: an app started or ended (X11 has `windows` below)
    ("session", "in.docketrun.Pc1", "in.docketrun.Pc1", "AppsChanged", "windows"),
]


def say(message: dict) -> None:
    print(json.dumps(message), flush=True)


class Keys:
    """One Gio.Settings for each place, and a handler for each key that is watched."""

    def __init__(self):
        self.settings: dict = {}
        self.watched: dict = {}

    def watch(self, wanted: set) -> None:
        for one in set(self.watched) - wanted:
            settings, handler = self.watched.pop(one)
            settings.disconnect(handler)
        source = Gio.SettingsSchemaSource.get_default()
        for schema, key, path in wanted - set(self.watched):
            found = source.lookup(schema, True) if source else None
            bad = path is not None and not (path.startswith("/") and path.endswith("/") and "//" not in path)
            if found is None or not found.has_key(key) or (found.get_path() is None) == (path is None) or bad:
                continue                                # an unknown one would end this program
            settings = self.settings.get((schema, path))
            if settings is None:
                settings = self.settings[(schema, path)] = Gio.Settings.new_full(found, None, path)
            handler = settings.connect(f"changed::{key}", self._changed, [schema, key, path])
            settings.get_value(key)                     # GSettings only tells of keys that were read
            self.watched[(schema, key, path)] = (settings, handler)

    @staticmethod
    def _changed(_settings, _key, name: list) -> None:
        say({"changed": name})


def services() -> list:
    """Subscribes to what is there of each bus; a service that starts later, or again, is heard all the same."""
    buses = {}
    for name, kind in (("session", Gio.BusType.SESSION), ("system", Gio.BusType.SYSTEM)):
        try:
            buses[name] = Gio.bus_get_sync(kind, None)
        except GLib.Error:
            continue                                    # nobody is logged in: no session bus

    def signal(*_args, source):
        say({"from": source})

    def owner(_bus, _sender, _path, _iface, _member, args, source):
        if args.unpack()[2]:                            # it has a new owner: what was missed is read again
            say({"from": source})

    for bus, service, iface, member, source in SIGNALS:
        if bus not in buses:
            continue
        buses[bus].signal_subscribe(service, iface, member, None, None, Gio.DBusSignalFlags.NONE,
                                    lambda *a, s=source: signal(source=s))
        buses[bus].signal_subscribe("org.freedesktop.DBus", "org.freedesktop.DBus", "NameOwnerChanged",
                                    "/org/freedesktop/DBus", service, Gio.DBusSignalFlags.NONE,
                                    lambda *a, s=source: owner(*a, source=s))
    for bus in buses.values():                          # systemd only tells those who ask
        bus.call("org.freedesktop.systemd1", "/org/freedesktop/systemd1", "org.freedesktop.systemd1.Manager",
                 "Subscribe", None, None, Gio.DBusCallFlags.NO_AUTO_START, 5000, None, None)
    return list(buses.values())


def files() -> list:
    """The default apps and what starts at login are files. When editors and dev servers have taken all that this user may
    watch, only these two wait for the agent's slow look."""
    config = GLib.get_user_config_dir()
    monitors = []
    for path, look in ((f"{config}/mimeapps.list", "monitor_file"), (f"{config}/autostart", "monitor_directory")):
        try:
            monitor = getattr(Gio.File.new_for_path(path), look)(Gio.FileMonitorFlags.NONE, None)
        except GLib.Error:
            continue
        monitor.connect("changed", lambda *_: say({"from": "files"}))
        monitors.append(monitor)
    return monitors


def apps() -> object:
    """Apps that are installed or removed. GLib says `changed` for any file that moves in ~/.config as well, so the list
    itself is compared."""
    def listed() -> set:
        return {(one.get_id(), one.get_name(), one.should_show()) for one in Gio.AppInfo.get_all()}

    def look() -> bool:
        now = listed()
        if now != seen[0]:
            seen[0] = now
            say({"from": "apps"})
        return False

    def changed(*_) -> None:
        look()                                  # without a new look GLib does not tell of the next change
        GLib.timeout_add(500, look)             # a new file is often still empty when it is first told of
    monitor = Gio.AppInfoMonitor.get()
    monitor.connect("changed", changed)
    seen = [listed()]
    return monitor


def windows() -> object | None:
    """Windows that come or go on X11, where no extension says it: Wnck hears it from the window manager."""
    if os.environ.get("XDG_SESSION_TYPE") != "x11" or not os.environ.get("DISPLAY"):
        return None
    try:
        import gi
        gi.require_version("Gdk", "3.0")
        gi.require_version("Gtk", "3.0")
        gi.require_version("Wnck", "3.0")
        from gi.repository import Gdk, Wnck
    except (ImportError, ValueError):
        return None                             # the slow look of the list still finds them
    if Gdk.Display.get_default() is None:
        return None
    Wnck.set_client_type(Wnck.ClientType.PAGER)
    screen = Wnck.Screen.get_default()
    for what in ("window-opened", "window-closed"):
        screen.connect(what, lambda *_: say({"from": "windows"}))
    return screen


def main() -> None:
    loop = GLib.MainLoop()
    keys = Keys()
    held = services(), files(), apps(), windows()

    def told(message: dict) -> bool:
        keys.watch({tuple(one) for one in message["keys"]})
        say({"watching": message["seq"]})
        return False

    def read() -> None:
        for line in sys.stdin:
            GLib.idle_add(told, json.loads(line))
        GLib.idle_add(loop.quit)                        # the agent has gone or let go

    threading.Thread(target=read, daemon=True).start()
    loop.run()
    del held


if __name__ == "__main__":
    main()
