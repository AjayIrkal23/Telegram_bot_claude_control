"""The notification service of a desktop, for a private bus: `notices.py serve` owns the name and prints what comes as
one JSON line each; `notices.py picture SIDE` sends one with a picture of that size in it, as chat programs do."""
import json
import sys

from gi.repository import Gio, GLib

NAME, PATH = "org.freedesktop.Notifications", "/org/freedesktop/Notifications"
XML = f"""<node><interface name="{NAME}">
<method name="Notify"><arg type="s" direction="in"/><arg type="u" direction="in"/><arg type="s" direction="in"/>
<arg type="s" direction="in"/><arg type="s" direction="in"/><arg type="as" direction="in"/>
<arg type="a{{sv}}" direction="in"/><arg type="i" direction="in"/><arg type="u" direction="out"/></method>
<method name="GetServerInformation"><arg type="s" direction="out"/><arg type="s" direction="out"/>
<arg type="s" direction="out"/><arg type="s" direction="out"/></method>
<method name="GetCapabilities"><arg type="as" direction="out"/></method></interface></node>"""


def call(_bus, _sender, _path, _iface, method, args, invocation):
    if method == "Notify":
        print(json.dumps([args.get_child_value(n).unpack() for n in (0, 3, 4)]), flush=True)    # not the picture
        invocation.return_value(GLib.Variant("(u)", (1,)))
    elif method == "GetServerInformation":
        invocation.return_value(GLib.Variant("(ssss)", ("test", "test", "1", "1.2")))
    else:
        invocation.return_value(GLib.Variant("(as)", (["body", "body-markup"],)))


def serve() -> None:
    bus = Gio.bus_get_sync(Gio.BusType.SESSION)
    bus.register_object(PATH, Gio.DBusNodeInfo.new_for_xml(XML).interfaces[0], call, None, None)
    Gio.bus_own_name_on_connection(bus, NAME, Gio.BusNameOwnerFlags.NONE,
                                   lambda *_: print("owned", flush=True), None)
    GLib.MainLoop().run()


def picture(side: int) -> None:
    pixels = GLib.Variant("(iiibiiay)", (side, side, side * 4, True, 8, 4, b"\xc8" * side * side * 4))
    said = GLib.Variant("(susssasa{sv}i)", ("Chat", 0, "", "Asha", "with a picture", [], {"image-data": pixels}, -1))
    Gio.bus_get_sync(Gio.BusType.SESSION).call_sync(NAME, PATH, NAME, "Notify", said, None, 0, 5000, None)


if __name__ == "__main__":
    serve() if sys.argv[1] == "serve" else picture(int(sys.argv[2]))
