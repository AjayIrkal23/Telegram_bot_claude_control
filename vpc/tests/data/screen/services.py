"""Stand-ins on a private session bus for what a real desktop has: /usr/bin/python3 services.py <file> <name>… with the
names `session` (org.gnome.SessionManager), `notes` (org.freedesktop.Notifications) and `saver`
(org.gnome.ScreenSaver). Writes every call down. SIGUSR1 locks the screen of `saver`, SIGUSR2 unlocks it."""
import json
import signal
import sys

import gi

gi.require_version("Gio", "2.0")
from gi.repository import Gio, GLib  # noqa: E402

KNOWN = {
    "session": ("org.gnome.SessionManager", "/org/gnome/SessionManager",
                '<method name="Inhibit"><arg type="s" direction="in"/><arg type="u" direction="in"/><arg type="s" '
                'direction="in"/><arg type="u" direction="in"/><arg type="u" direction="out"/></method>'
                '<method name="Uninhibit"><arg type="u" direction="in"/></method>'),
    "notes": ("org.freedesktop.Notifications", "/org/freedesktop/Notifications",
              '<method name="Notify"><arg type="s" direction="in"/><arg type="u" direction="in"/><arg type="s" '
              'direction="in"/><arg type="s" direction="in"/><arg type="s" direction="in"/><arg type="as" '
              'direction="in"/><arg type="a{sv}" direction="in"/><arg type="i" direction="in"/><arg type="u" '
              'direction="out"/></method>'),
    "saver": ("org.gnome.ScreenSaver", "/org/gnome/ScreenSaver",
              '<method name="GetActive"><arg type="b" direction="out"/></method>'
              '<signal name="ActiveChanged"><arg type="b"/></signal>')}
log = open(sys.argv[1], "w", buffering=1)
bus = Gio.bus_get_sync(Gio.BusType.SESSION, None)
locked = False


def called(_bus, _sender, _path, _interface, method, args, invocation):
    log.write(json.dumps({"call": method, "args": args.unpack()}) + "\n")
    answer = {"Inhibit": ("(u)", (7,)), "Notify": ("(u)", (1,)), "GetActive": ("(b)", (locked,))}.get(method)
    invocation.return_value(GLib.Variant(*answer) if answer else None)


def lock(on):
    global locked
    locked = on
    bus.emit_signal(None, KNOWN["saver"][1], KNOWN["saver"][0], "ActiveChanged", GLib.Variant("(b)", (on,)))
    return True


for wanted in sys.argv[2:]:
    name, path, methods = KNOWN[wanted]
    about = Gio.DBusNodeInfo.new_for_xml(f'<node><interface name="{name}">{methods}</interface></node>')
    bus.register_object(path, about.interfaces[0], called, None, None)
    Gio.bus_own_name_on_connection(bus, name, Gio.BusNameOwnerFlags.NONE, None, None)
GLib.unix_signal_add(GLib.PRIORITY_DEFAULT, signal.SIGUSR1, lock, True)
GLib.unix_signal_add(GLib.PRIORITY_DEFAULT, signal.SIGUSR2, lock, False)
GLib.timeout_add(200, lambda: log.write('{"call": "ready"}\n') and False)
GLib.MainLoop().run()
