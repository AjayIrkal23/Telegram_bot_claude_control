#!/usr/bin/python3
"""The programs of the desktop: JSON on stdin, JSON on stdout. Run with the session's environment, else the snaps are
missing from the list.

    {"op": "list"}                          [{"id", "name", "icon", "file", "snap"}]
    {"op": "icons", "ids": [...]}           {id: "data:image/png;base64,…"}
    {"op": "types", "kinds": {kind: [mime]}}  {kind: {"default": id|null, "apps": [ids]}}"""
import base64
import json
import os
import sys

from gi.repository import Gio, GLib

SNAPS = "/var/lib/snapd/desktop/applications/"
LARGEST = 50_000                                # bytes of one picture; a hundred of them have to fit into one message
KINDS = {".png": "image/png", ".svg": "image/svg+xml"}


def shown() -> list:
    return [one for one in Gio.AppInfo.get_all() if one.should_show() and one.get_id()]


def listed() -> list:
    found = []
    for app in shown():
        file = app.get_filename() or ""
        icon = app.get_icon()
        snap = app.get_string("X-SnapInstanceName") if file.startswith(SNAPS) else None
        found.append({"id": app.get_id(), "name": app.get_display_name(), "icon": icon.to_string() if icon else "",
                      "file": file, "snap": snap})
    return sorted(found, key=lambda one: one["name"].lower())


def _picture(icon, theme) -> str | None:
    """A small PNG or SVG as it is; a larger one, or another kind (xpm, jpeg), scaled down to a PNG."""
    from gi.repository import GdkPixbuf
    if isinstance(icon, Gio.FileIcon):
        path = icon.get_file().get_path()
    else:
        found = theme.lookup_by_gicon(icon, 96, 0) if icon else None
        path = found.get_filename() if found else None
    if not path or not os.path.isfile(path):
        return None
    kind = KINDS.get(os.path.splitext(path)[1].lower())
    try:
        if kind and os.path.getsize(path) <= LARGEST:
            with open(path, "rb") as file:
                data = file.read()
            if kind == "image/png" and not data.startswith(b"\x89PNG"):
                return None
        else:
            kind = "image/png"
            data = GdkPixbuf.Pixbuf.new_from_file_at_size(path, 96, 96).save_to_bufferv("png", [], [])[1]
    except (OSError, GLib.Error):
        return None
    return f"data:{kind};base64,{base64.b64encode(data).decode()}"


def icons(ids: list) -> dict:
    import gi
    gi.require_version("Gtk", "3.0")
    gi.require_version("Gdk", "3.0")
    from gi.repository import Gtk
    theme = Gtk.IconTheme.new()
    theme.set_custom_theme("Yaru")
    wanted = {app.get_id(): app.get_icon() for app in shown()}
    found = {one: _picture(wanted.get(one), theme) for one in ids}
    return {one: picture for one, picture in found.items() if picture}


def types(kinds: dict) -> dict:
    found = {}
    for kind, mimes in kinds.items():
        default = next((d.get_id() for m in mimes if (d := Gio.AppInfo.get_default_for_type(m, False))), None)
        apps = {a.get_id(): None for m in mimes for a in Gio.AppInfo.get_all_for_type(m) if a.should_show()}
        found[kind] = {"default": default, "apps": list(apps)}
    return found


def main() -> None:
    ask = json.load(sys.stdin)
    answer = {"list": listed, "icons": lambda: icons(ask["ids"]), "types": lambda: types(ask["kinds"])}[ask["op"]]()
    json.dump(answer, sys.stdout)


if __name__ == "__main__":
    main()
