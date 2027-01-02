#!/usr/bin/python3
"""The clipboard of an X11 desktop (girni). There is no clipboard manager there, so whoever puts a text in has to stay.

    get      {"text": "…"} on stdout, and ends
    hold     reads {"text": "…"} from stdin, takes the clipboard, says "ok" and stays until another takes it"""
import json
import sys

import gi

gi.require_version("Gtk", "3.0")
gi.require_version("Gdk", "3.0")
from gi.repository import Gdk, GLib, Gtk  # noqa: E402


def _ours(owner) -> bool:
    """Our own taking of the clipboard is announced too, and only another program may end this one. Who it is shows in
    the window, never in the text: Gtk hands out every line end as a newline."""
    return owner is not None and owner.get_window_type() != Gdk.WindowType.FOREIGN


def main() -> None:
    board = Gtk.Clipboard.get(Gdk.SELECTION_CLIPBOARD)
    if sys.argv[1:] == ["hold"]:
        board.set_text(json.loads(sys.stdin.readline())["text"], -1)
        Gdk.Display.get_default().sync()
        board.connect("owner-change", lambda _, event: _ours(event.owner) or Gtk.main_quit())
        GLib.idle_add(lambda: print("ok", flush=True))
        Gtk.main()
        return
    json.dump({"text": board.wait_for_text() or ""}, sys.stdout)


if __name__ == "__main__":
    main()
