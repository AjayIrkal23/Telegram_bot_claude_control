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

from gi.repository import Gio

SNAPS = "/var/lib/snapd/desktop/applications/"
LARGEST = 200_000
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


def _picture(name: str, theme) -> str | None:
    path = name if os.path.isabs(name) else None
    if path is None:
        found = theme.lookup_icon(name, 96, 0) if name else None
        path = found.get_filename() if found else None
    kind = KINDS.get(os.path.splitext(path or "")[1].lower())
    if not kind:
        return None
    try:
        with open(path, "rb") as file:
            data = file.read(LARGEST + 1)
    except OSError:
        return None
    return None if len(data) > LARGEST else f"data:{kind};base64,{base64.b64encode(data).decode()}"


def icons(ids: list) -> dict:
    import gi
    gi.require_version("Gtk", "3.0")
    from gi.repository import Gtk
    theme = Gtk.IconTheme.new()
    theme.set_custom_theme("Yaru")
    names = {app.get_id(): app.get_icon().to_string() for app in shown() if app.get_icon()}
    found = {one: _picture(names.get(one, ""), theme) for one in ids}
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
