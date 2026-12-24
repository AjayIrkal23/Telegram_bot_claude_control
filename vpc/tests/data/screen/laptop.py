"""Plays Deskflow on a private GNOME Shell: /usr/bin/python3 laptop.py <file>. When the pointer leaves the first
monitor on its left side, this takes mouse and keyboard, as if they went on to a laptop. SIGUSR1 moves the pointer
there, as a hand would. Writes down when it has them and when they are taken back."""
import json
import signal
import sys
import time

import gi

gi.require_version("Gio", "2.0")
from gi.repository import Gio, GLib  # noqa: E402

CAPTURE, REMOTE = "org.gnome.Mutter.InputCapture", "org.gnome.Mutter.RemoteDesktop"
log = open(sys.argv[1], "w", buffering=1)
bus = Gio.bus_get_sync(Gio.BusType.SESSION, None)


def note(ev):
    log.write(json.dumps({"ev": ev, "at": time.monotonic()}) + "\n")


def call(name, path, part, method, args=None):
    return bus.call_sync(name, path, f"{name}{part}", method, args, None, 0, 5000, None).unpack()


def move(x, y):
    call(REMOTE, hand, ".Session", "NotifyPointerMotionRelative", GLib.Variant("(dd)", (x, y)))


def leave():
    for step in (300, 200, *([-100] * 40)):     # into the screen first: only who crosses the edge has left
        move(step, 300 if step > 0 else 0)
        time.sleep(0.005)
    return True


session, = call(CAPTURE, "/org/gnome/Mutter/InputCapture", "", "CreateSession", GLib.Variant("(u)", (3,)))
serial, zones = call(CAPTURE, session, ".Session", "GetZones")
high = next(one[1] for one in zones if one[2] == 0)
call(CAPTURE, session, ".Session", "AddBarrier", GLib.Variant("(u(iiii))", (serial, (0, 0, 0, high))))
call(CAPTURE, session, ".Session", "Enable")
for signal_name in ("Activated", "Deactivated"):
    bus.signal_subscribe(CAPTURE, f"{CAPTURE}.Session", signal_name, session, None, 0, lambda *got: note(got[4]))
hand, = call(REMOTE, "/org/gnome/Mutter/RemoteDesktop", "", "CreateSession")
call(REMOTE, hand, ".Session", "Start")
move(0, 0)
GLib.unix_signal_add(GLib.PRIORITY_DEFAULT, signal.SIGUSR1, leave)
GLib.timeout_add(300, lambda: note("ready"))
GLib.MainLoop().run()
