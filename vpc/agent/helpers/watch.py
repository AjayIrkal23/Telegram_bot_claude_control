#!/usr/bin/python3
"""Says what changes at the PC, for as long as a page is open: the GSettings keys it is told to watch, Mutter's monitors
and the signals of the services that rows are read from. Lines of JSON, until stdin ends.

    in   {"seq": 1, "keys": [[schema, key, path|null], …]}          the whole set, each time
    out  {"watching": 1}   {"changed": [schema, key, path]}   {"from": "power"}

A value is not sent from here: the agent reads it where it reads every value."""
import json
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
    """The default apps and what starts at login are files."""
    config = GLib.get_user_config_dir()
    monitors = []
    for path, look in ((f"{config}/mimeapps.list", "monitor_file"), (f"{config}/autostart", "monitor_directory")):
        monitor = getattr(Gio.File.new_for_path(path), look)(Gio.FileMonitorFlags.NONE, None)
        monitor.connect("changed", lambda *_: say({"from": "files"}))
        monitors.append(monitor)
    return monitors


def main() -> None:
    loop = GLib.MainLoop()
    keys = Keys()
    held = services(), files()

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
