#!/usr/bin/python3
"""Reads and writes GSettings for the agent: JSON on stdin, JSON on stdout. Only `gi` can do this, and no venv has it.

    {"ops": [{"op": "read"|"write"|"reset", "schema", "key", "path"?, "value"?}, {"op": "keys", "schema", "path"?}]}
    {"results": [{"ok": true, …} | {"ok": false, "why": "op|schema|key|path|type|range|readonly"}]}

An unknown schema or key ends a GLib program, so both are looked up before anything is made of them. A value comes as
JSON and is turned into the key's own type; a text is never parsed."""
import json
import sys

from gi.repository import Gio, GLib

_WHOLE = {"n": (-2**15, 2**15 - 1), "q": (0, 2**16 - 1), "i": (-2**31, 2**31 - 1), "u": (0, 2**32 - 1),
          "x": (-2**63, 2**63 - 1), "t": (0, 2**64 - 1)}


class Refused(Exception):
    pass


def _text(value) -> bool:
    return isinstance(value, str) and "\0" not in value


def _variant(kind: str, value):
    if kind == "b" and isinstance(value, bool):
        return GLib.Variant(kind, value)
    if kind in _WHOLE and type(value) is int and _WHOLE[kind][0] <= value <= _WHOLE[kind][1]:
        return GLib.Variant(kind, value)
    if kind == "d" and type(value) in (int, float) and abs(value) <= sys.float_info.max:
        return GLib.Variant(kind, float(value))
    if kind == "s" and _text(value):
        return GLib.Variant(kind, value)
    if kind == "as" and isinstance(value, list) and all(map(_text, value)):
        return GLib.Variant(kind, value)
    if kind == "a(ss)" and isinstance(value, list) and all(
            isinstance(one, list) and len(one) == 2 and all(map(_text, one)) for one in value):
        return GLib.Variant(kind, [tuple(one) for one in value])
    raise Refused("type")


def _settings(op: dict):
    source = Gio.SettingsSchemaSource.get_default()
    schema = source.lookup(str(op.get("schema")), True) if source else None
    if schema is None:
        raise Refused("schema")
    path = op.get("path")
    if schema.get_path() is not None:               # a fixed place: none may be named
        if path is not None:
            raise Refused("path")
    elif not (isinstance(path, str) and path.startswith("/") and path.endswith("/") and "//" not in path):
        raise Refused("path")
    return schema, Gio.Settings.new_full(schema, None, path)


def _read(schema, settings, name: str) -> dict:
    key = schema.get_key(name)
    value = settings.get_value(name)
    found = {"ok": True, "value": value.unpack(), "type": value.get_type_string(),
             "default": settings.get_default_value(name).unpack(),
             "user": settings.get_user_value(name) is not None, "writable": settings.is_writable(name)}
    kind, limits = key.get_range().unpack()
    if kind == "enum":
        found["choices"] = list(limits)
    elif kind == "range":
        found["range"] = list(limits)
    return found


def _do(op: dict) -> dict:
    what = op.get("op")
    if what not in ("read", "write", "reset", "keys"):
        raise Refused("op")
    schema, settings = _settings(op)
    if what == "keys":
        return {"ok": True, "keys": [
            {"key": name, "type": schema.get_key(name).get_value_type().dup_string(),
             "summary": schema.get_key(name).get_summary() or ""} for name in sorted(schema.list_keys())]}
    name = op.get("key")
    if not isinstance(name, str) or not schema.has_key(name):
        raise Refused("key")
    if what == "read":
        Gio.Settings.sync()             # else dconf answers with what was just written, also when it cannot store it
        return _read(schema, settings, name)
    if not settings.is_writable(name):
        raise Refused("readonly")
    if what == "reset":
        settings.reset(name)
        return {"ok": True}
    kind = schema.get_key(name).get_value_type().dup_string()
    value = _variant(kind, op.get("value"))
    if not schema.get_key(name).range_check(value):
        raise Refused("range")
    if not settings.set_value(name, value):
        raise Refused("readonly")
    return {"ok": True}


def _one(op) -> dict:
    try:
        return _do(op if isinstance(op, dict) else {})
    except Refused as error:
        return {"ok": False, "why": str(error)}


def main() -> None:
    ops = json.load(sys.stdin)["ops"]
    results = [_one(op) for op in ops]
    Gio.Settings.sync()                 # on the disk before this program ends
    json.dump({"results": results}, sys.stdout)


if __name__ == "__main__":
    main()
