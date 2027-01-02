"""The layout that the app sends for `display.apply` (contracts 10.3), checked against what Mutter lists now:
connectors, modes and scales are looked up, never taken as they come."""
import json

from ..context import VpcError
from .displays import modes, rows

_KEYS = {"connector", "mode", "x", "y", "scale", "transform", "primary", "enabled", "mirror_of"}
_NAMES = ("mode", "mirror_of")
_PLACE = 32767


def _wrong(text: str):
    raise VpcError("bad_args", text)


def _given(text: str, connectors: set) -> dict:
    try:
        found = json.loads(text)
        by = {one["connector"]: one for one in found}
        if len(by) != len(found) or any(set(one) - _KEYS for one in found):
            _wrong("The layout names a monitor twice or something that is not known.")
        if not all(isinstance(one.get(name), (str, type(None))) for one in found for name in _NAMES):
            raise TypeError
    except (ValueError, TypeError, KeyError, RecursionError):
        _wrong("The layout cannot be read.")
    if set(by) != connectors:
        _wrong("The layout has to name every monitor that is connected, and no other.")
    return by


def _monitor(one: dict, known: dict) -> tuple[dict, float, dict]:
    """The logical monitor that this entry describes, its scale and its mode."""
    mode = known.get(one.get("mode"))
    if mode is None:
        _wrong("That resolution is not one of this monitor.")
    x, y, transform, scale = one.get("x"), one.get("y"), one.get("transform"), one.get("scale")
    if type(x) is not int or type(y) is not int or not 0 <= x <= _PLACE or not 0 <= y <= _PLACE:
        _wrong("A monitor lies outside the desk.")
    if type(transform) is not int or not 0 <= transform <= 7:
        _wrong("That is no orientation.")
    near = [s for s in mode["scales"] if type(scale) in (int, float) and s - 0.005 < scale < s + 0.005]
    if not near:
        _wrong("That scale is not offered for this resolution.")
    place = {"x": x, "y": y, "scale": near[0], "transform": transform, "primary": one.get("primary") is True,
             "monitors": [{"connector": one["connector"], "mode": mode["id"]}]}
    return place, near[0], mode


def parse(data, text: str) -> list[dict]:
    """The logical monitors of the layout. Raises `bad_args` with what is wrong."""
    known = modes(data)
    by = _given(text, set(known))
    on = {name: one for name, one in by.items() if one.get("enabled") is True}
    if not on:
        _wrong("At least one monitor has to stay on.")
    places, sizes = {}, {}
    for name, one in on.items():
        if not one.get("mirror_of"):
            places[name], _, mode = _monitor(one, known[name])
            sizes[name] = (mode["w"], mode["h"])
    for name, one in on.items():
        target = one.get("mirror_of")
        if target:
            mode = known[name].get(one.get("mode"))
            if target not in places or mode is None or (mode["w"], mode["h"]) != sizes[target]:
                _wrong("A mirrored monitor needs the same resolution as the one that it shows.")
            places[target]["monitors"].append({"connector": name, "mode": mode["id"]})
    if sum(one["primary"] for one in places.values()) != 1:
        _wrong("Exactly one monitor is the main one.")
    return list(places.values())


def fitted(data, layout: list[dict]) -> list[dict]:
    """A saved layout without what was unplugged meanwhile; one monitor of it stays the main one."""
    known = modes(data)
    found = []
    for one in layout:
        members = [m for m in one["monitors"] if m["mode"] in known.get(m["connector"], {})]
        if members:
            found.append(one | {"monitors": members})
    if found and not any(one["primary"] for one in found):
        found[0] = found[0] | {"primary": True}
    return found


def joined(data, layout: list[dict]) -> list[dict]:
    """The same monitors side by side from the left edge: Mutter refuses the gap that an unplugged one leaves."""
    known, logical = modes(data), rows(data)["layout_mode"] == 1
    found, x = [], 0
    for one in sorted(layout, key=lambda one: (one["x"], one["y"])):
        found.append(one | {"x": x, "y": 0})
        mode = known[one["monitors"][0]["connector"]][one["monitors"][0]["mode"]]
        width = mode["h"] if one["transform"] % 2 else mode["w"]
        x += round(width / one["scale"]) if logical else width
    return found
