"""A window over the whole first monitor that writes down what reaches it, one JSON line each: the proof of the cases
on the test machines that a click, the wheel, a key or a text arrived. It turns light at a click. Runs under
/usr/bin/python3 inside a machine: `probe_window.py <log> [window title]`."""
import json
import sys

import gi

gi.require_version("Gtk", "3.0")
gi.require_version("Gdk", "3.0")
from gi.repository import Gdk, GLib, Gtk  # noqa: E402

LOG = sys.argv[1]
CSS = b"#probe { background: #202020; } #probe.lit { background: #e0e0e0; }"


def say(**what) -> None:
    with open(LOG, "a", encoding="utf-8") as file:
        file.write(json.dumps(what) + "\n")


def clicked(area, event) -> bool:
    say(ev="press", b=event.button, x=round(event.x_root), y=round(event.y_root))
    style = area.get_style_context()
    (style.remove_class if style.has_class("lit") else style.add_class)("lit")
    return True


GLib.set_prgname("vpc-probe")                       # what the window says it belongs to (WM_CLASS)
Gdk.set_program_class("vpc-probe")
provider = Gtk.CssProvider()
provider.load_from_data(CSS)
Gtk.StyleContext.add_provider_for_screen(Gdk.Screen.get_default(), provider, Gtk.STYLE_PROVIDER_PRIORITY_APPLICATION)
window = Gtk.Window(title=sys.argv[2] if len(sys.argv) > 2 else "vpc probe")
entry, area = Gtk.Entry(), Gtk.EventBox(name="probe")
area.add_events(Gdk.EventMask.BUTTON_PRESS_MASK | Gdk.EventMask.BUTTON_RELEASE_MASK | Gdk.EventMask.SCROLL_MASK)
area.connect("button-press-event", clicked)
area.connect("button-release-event", lambda _, e: say(ev="release", b=e.button) or True)
area.connect("scroll-event", lambda _, e: say(ev="scroll", way=e.direction.value_nick) or True)
window.connect("key-press-event", lambda _, e: say(ev="down", key=Gdk.keyval_name(e.keyval)))
window.connect("key-release-event", lambda _, e: say(ev="up", key=Gdk.keyval_name(e.keyval)))
entry.connect("changed", lambda *_: say(ev="text", text=entry.get_text()))
box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL)
box.pack_start(entry, False, False, 0)
box.pack_start(area, True, True, 0)
window.add(box)
window.connect("destroy", Gtk.main_quit)
window.fullscreen()
window.show_all()
entry.grab_focus()
say(ev="ready")
Gtk.main()
