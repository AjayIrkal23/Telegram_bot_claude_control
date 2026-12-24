"""A window for the tests, on X11 and on Wayland: /usr/bin/python3 window.py <file>. It fills the monitor, has a field
for text on top and writes down whatever reaches it, one line of JSON each. Its ground changes its colour with every
key and click, so that a test sees in the picture when an input has arrived. SIGUSR1 clears the field, SIGUSR2 puts
"from the window é" into the clipboard."""
import json
import signal
import sys
import time

import gi

gi.require_version("Gtk", "3.0")
gi.require_version("Gdk", "3.0")
from gi.repository import Gdk, GLib, Gtk  # noqa: E402

log = open(sys.argv[1], "w", buffering=1)
count = 0


def note(ev, **more):
    log.write(json.dumps({"ev": ev, "at": time.monotonic(), **more}) + "\n")


def flip():
    global count
    count += 1
    ground.override_background_color(Gtk.StateFlags.NORMAL, Gdk.RGBA(*((0.85, 0.85, 0.85, 1) if count % 2 else
                                                                      (0.12, 0.12, 0.12, 1))))


def place(event):
    """In the window, which fills the monitor; the event counts from the part of it that it hit."""
    x, y = event.x, event.y
    part = event.window
    while part is not None and part != window.get_window():
        x, y = part.coords_to_parent(x, y)
        part = part.get_parent()
    return {"x": int(x + 0.5), "y": int(y + 0.5)}


def heard(_window, event):
    kind = event.type
    if kind in (Gdk.EventType.KEY_PRESS, Gdk.EventType.KEY_RELEASE):
        down = kind == Gdk.EventType.KEY_PRESS
        note("key", down=down, name=Gdk.keyval_name(event.keyval), code=event.hardware_keycode,
             mods=int(event.state) & 0x4D)
        if down:
            flip()
    elif kind in (Gdk.EventType.BUTTON_PRESS, Gdk.EventType.BUTTON_RELEASE):
        down = kind == Gdk.EventType.BUTTON_PRESS
        note("button", down=down, number=event.button, **place(event))
        if down:
            flip()
    elif kind == Gdk.EventType.SCROLL:
        note("wheel", way=event.direction.value_nick, delta=[round(one, 2) for one in event.get_scroll_deltas()[1:]])
    elif kind == Gdk.EventType.MOTION_NOTIFY:
        note("move", **place(event))
    return False


def copy(*_):
    Gtk.Clipboard.get(Gdk.SELECTION_CLIPBOARD).set_text("from the window é", -1)
    note("copied")
    return True


window = Gtk.Window(title="vpc test")
box, field, ground = Gtk.Box(orientation=Gtk.Orientation.VERTICAL), Gtk.Entry(), Gtk.EventBox()
box.pack_start(field, False, False, 0)
box.pack_start(ground, True, True, 0)
window.add(box)
window.add_events(Gdk.EventMask.POINTER_MOTION_MASK | Gdk.EventMask.SCROLL_MASK | Gdk.EventMask.BUTTON_PRESS_MASK
                  | Gdk.EventMask.BUTTON_RELEASE_MASK)
ground.add_events(Gdk.EventMask.POINTER_MOTION_MASK | Gdk.EventMask.SCROLL_MASK)
for one in ("key-press-event", "key-release-event", "button-press-event", "button-release-event", "scroll-event",
            "motion-notify-event"):
    window.connect(one, heard)
field.connect("changed", lambda _: note("text", text=field.get_text()))
flip()
if Gdk.Display.get_default().get_name().startswith(":"):        # no window manager here
    area = Gdk.Display.get_default().get_monitor(0).get_geometry()
    window.set_default_size(area.width, area.height)
    window.connect("map-event", lambda *_: window.get_window().focus(0) or False)
else:
    window.fullscreen()
GLib.unix_signal_add(GLib.PRIORITY_DEFAULT, signal.SIGUSR1, lambda: field.set_text("") or True)
GLib.unix_signal_add(GLib.PRIORITY_DEFAULT, signal.SIGUSR2, copy)
window.show_all()
field.grab_focus()
GLib.timeout_add(500, lambda: note("ready", w=window.get_allocated_width(), h=window.get_allocated_height()))
Gtk.main()
