#!/usr/bin/python3
"""One call to our GNOME extension, `in.docketrun.Pc1`. Its argument comes on stdin, because a long clipboard text does
not fit into the arguments of a program. {"method", "arg"?} -> {"value"}."""
import json
import re
import sys

from gi.repository import Gio, GLib

NAME, PATH = "in.docketrun.Pc1", "/in/docketrun/Pc1"
ARGS = {"Windows": None, "GetClipboard": None, "Activate": "(t)", "Minimize": "(t)", "Close": "(t)",
        "SetClipboard": "(s)"}


def main() -> None:
    ask = json.load(sys.stdin)
    kind = ARGS[ask["method"]]
    try:
        bus = Gio.bus_get_sync(Gio.BusType.SESSION, None)
        answer = bus.call_sync(NAME, PATH, NAME, ask["method"], GLib.Variant(kind, (ask["arg"],)) if kind else None,
                               None, Gio.DBusCallFlags.NO_AUTO_START, 10_000, None).unpack()
    except GLib.Error as error:                         # the line is shown to him, without D-Bus's own names
        sys.exit(re.sub(r"^GDBus\.Error:[\w.]+: ", "", error.message))
    json.dump({"value": answer[0] if answer else None}, sys.stdout)


if __name__ == "__main__":
    main()
