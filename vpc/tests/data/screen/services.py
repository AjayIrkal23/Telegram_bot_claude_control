"""Stand-ins on a private session bus for what a real desktop has: /usr/bin/python3 services.py <file> <name>… with the
names `session` (org.gnome.SessionManager), `notes` (org.freedesktop.Notifications), `saver`
(org.gnome.ScreenSaver) and `shell` (org.gnome.Shell, only the name). Writes every call down. SIGUSR1 locks the screen
of `saver`, SIGUSR2 unlocks it.

With `orders` (test.Orders) the test says through `Do(<JSON>)` what the desktop does next, and `notes` gives each new
notice an id of its own: {"do": "press", "id", "action"} a button, {"do": "shut", "id"} a notice is closed,
{"do": "drop" | "take", "name"} a name goes or comes back, {"do": "hold" | "refuse", "on"} `Notify` waits or fails."""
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
              'direction="out"/></method><method name="CloseNotification"><arg type="u" direction="in"/></method>'),
    "saver": ("org.gnome.ScreenSaver", "/org/gnome/ScreenSaver",
              '<method name="GetActive"><arg type="b" direction="out"/></method>'
              '<signal name="ActiveChanged"><arg type="b"/></signal>'),
    "shell": ("org.gnome.Shell", "/org/gnome/Shell", ""),
    "orders": ("test.Orders", "/test/Orders", '<method name="Do"><arg type="s" direction="in"/></method>')}
log = open(sys.argv[1], "w", buffering=1)
bus = Gio.bus_get_sync(Gio.BusType.SESSION, None)
locked = False
ordered = "orders" in sys.argv[2:]
owned: dict = {}
state = {"hold": False, "refuse": False}
held: list = []                                 # answers to `Notify` that wait for the order to let go
live: set = set()                               # ids of the notices that are there
last = 0


def called(_bus, _sender, _path, _interface, method, args, invocation):
    values = args.unpack()
    if method == "Do":
        return order(json.loads(values[0]), invocation)
    line = {"call": method, "args": values}
    if ordered and method == "Notify":
        return notify(line, values[1], invocation)
    if ordered and method == "CloseNotification" and values[0] in live:
        live.discard(values[0])
        closed(values[0], 3)                    # 3: closed by this call
    log.write(json.dumps(line) + "\n")
    answer = {"Inhibit": ("(u)", (7,)), "Notify": ("(u)", (1,)), "GetActive": ("(b)", (locked,))}.get(method)
    invocation.return_value(GLib.Variant(*answer) if answer else None)


def notify(line, replaces, invocation):
    """As GNOME does it: the same id for a notice that is still there, else a new one."""
    global last
    if state["refuse"]:
        log.write(json.dumps(line) + "\n")
        return invocation.return_dbus_error("org.freedesktop.DBus.Error.Failed", "refused")
    if replaces not in live:
        last += 1
        replaces = last
        live.add(replaces)
    log.write(json.dumps(line | {"id": replaces}) + "\n")
    answer = GLib.Variant("(u)", (replaces,))
    if state["hold"]:
        held.append((invocation, answer))
    else:
        invocation.return_value(answer)


def order(what, invocation):
    do, notes = what["do"], KNOWN["notes"]
    if do == "press":
        bus.emit_signal(None, notes[1], notes[0], "ActionInvoked", GLib.Variant("(us)", (what["id"], what["action"])))
    elif do == "shut":
        live.discard(what["id"])
        closed(what["id"], 2)                   # 2: the person at the PC closed it
    elif do == "drop":
        Gio.bus_unown_name(owned.pop(what["name"]))
        if what["name"] == "notes":
            live.clear()                        # a service that starts anew knows none of them
    elif do == "take":
        own(what["name"])
    else:
        state[do] = what["on"]
        if not state["hold"]:
            while held:
                waiting, answer = held.pop(0)
                waiting.return_value(answer)
    log.write(json.dumps({"order": what}) + "\n")
    invocation.return_value(None)


def closed(number, reason):
    notes = KNOWN["notes"]
    bus.emit_signal(None, notes[1], notes[0], "NotificationClosed", GLib.Variant("(uu)", (number, reason)))


def lock(on):
    global locked
    locked = on
    bus.emit_signal(None, KNOWN["saver"][1], KNOWN["saver"][0], "ActiveChanged", GLib.Variant("(b)", (on,)))
    return True


def own(wanted):
    owned[wanted] = Gio.bus_own_name_on_connection(bus, KNOWN[wanted][0], Gio.BusNameOwnerFlags.NONE, None, None)


for wanted in sys.argv[2:]:
    name, path, methods = KNOWN[wanted]
    about = Gio.DBusNodeInfo.new_for_xml(f'<node><interface name="{name}">{methods}</interface></node>')
    bus.register_object(path, about.interfaces[0], called, None, None)
    own(wanted)
GLib.unix_signal_add(GLib.PRIORITY_DEFAULT, signal.SIGUSR1, lock, True)
GLib.unix_signal_add(GLib.PRIORITY_DEFAULT, signal.SIGUSR2, lock, False)
GLib.timeout_add(200, lambda: log.write('{"call": "ready"}\n') and False)
GLib.MainLoop().run()
