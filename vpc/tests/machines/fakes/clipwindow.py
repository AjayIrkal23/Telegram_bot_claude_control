"""A program of the PC with a clipboard, as a window: on Wayland only the window that has the focus may take or read the
clipboard, so each acts once it has it. Runs under /usr/bin/python3 inside a test machine:

    clipwindow.py hold <text> vpc-hold     puts the text there, says "held" and goes on holding it
    clipwindow.py read <file> vpc-hold     writes what is there into the file and ends"""
import sys

import gi

gi.require_version("Gtk", "3.0")
gi.require_version("Gdk", "3.0")
from gi.repository import Gdk, GLib, Gtk  # noqa: E402

DO, WHAT = sys.argv[1], sys.argv[2]


def act() -> bool:
    board = Gtk.Clipboard.get(Gdk.SELECTION_CLIPBOARD)
    if DO == "hold":
        board.set_text(WHAT, -1)
        print("held", flush=True)
    else:
        with open(WHAT, "w", encoding="utf-8") as file:
            file.write(board.wait_for_text() or "")
        Gtk.main_quit()
    return False


window = Gtk.Window(title="vpc clipboard")
window.set_default_size(400, 200)
window.connect("focus-in-event", lambda *_: GLib.timeout_add(500, act) and False)
window.show_all()
window.present()
Gtk.main()
