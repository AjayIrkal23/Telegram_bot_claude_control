"""Two windows in the private shell of a test: /usr/bin/python3 windows.py TITLE… Each says when it is closed."""
import sys

import gi

gi.require_version("Gtk", "3.0")
from gi.repository import Gtk  # noqa: E402


def closed(window, _event):
    print(f"closed {window.get_title()}", flush=True)
    return False


made = []
for title in sys.argv[1:]:
    window = Gtk.Window(title=title)
    window.set_default_size(300, 200)
    window.connect("delete-event", closed)
    window.show_all()
    made.append(window)
print("ready", flush=True)
Gtk.main()
