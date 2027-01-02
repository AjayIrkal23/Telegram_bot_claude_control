"""Whether a value from the app fits its row: of its kind, within its limits, one of its choices. Schema, key and
command never come from the app; only the value does, and only after this."""
import sys

from ..context import VpcError
from . import custom

_WHOLE = "nqiuxt"
_MOST = 100


def _wrong(text: str):
    raise VpcError("bad_args", text)


def _number(view: dict, value, key_type: str | None):
    if type(value) not in (int, float) or not abs(value) <= sys.float_info.max:     # also a NaN, and 1 with 400 zeros
        _wrong("A number.")
    low, high = view.get("min"), view.get("max")
    if (low is not None and value < low) or (high is not None and value > high):
        _wrong(f"A number from {low} to {high}.")
    if key_type and key_type in _WHOLE:
        if value != int(value):
            _wrong("A whole number.")
        return int(value)
    return value


def _choice(view: dict, value):
    for one in view.get("options") or []:
        same = type(one["v"]) is type(value) or {type(one["v"]), type(value)} <= {int, float}
        if same and one["v"] == value:
            return one["v"]
    _wrong("That is not one of the choices.")


def _list(view: dict, value, pattern):
    if not isinstance(value, list) or len(value) > _MOST or not all(isinstance(one, str) for one in value):
        _wrong("A list.")
    if len(set(value)) != len(value):
        _wrong("Each entry once.")
    listed = view.get("options")
    if listed is not None and not set(value) <= {one["v"] for one in listed}:
        _wrong("That list names something that this PC does not have.")
    if pattern and not all(pattern.fullmatch(one) for one in value):
        _wrong("That is no key.")
    if not all(len(one) <= 200 and one.isprintable() for one in value):
        _wrong("Each entry is one short line.")
    return value


def fits(row, view: dict, value, key_type: str | None = None):
    """The value as the key takes it, or `bad_args`."""
    kind = view["kind"]
    if row.via == "custom":
        return custom.check(value, view["value"])
    if kind == "toggle":
        return value if isinstance(value, bool) else _wrong("On or off.")
    if kind == "choice":
        return _choice(view, value)
    if kind in ("slider", "number"):
        return _number(view, value, key_type)
    if kind == "list":
        if row.via != "shortcut":
            return _list(view, value, None)
        if isinstance(value, list):
            value = [one for one in value if one != ""]     # GNOME writes "" for a shortcut that is off
        return _list(view, value, custom.BINDING)
    if kind == "action":
        return True if value is True else _wrong("This is a button.")
    if kind == "text" and isinstance(value, str) and len(value) <= 200 and value.isprintable():
        if row.via == "colour" and not (len(value) == 7 and value[0] == "#" and
                                        all(c in "0123456789abcdefABCDEF" for c in value[1:])):
            _wrong("A colour as #ff0000.")
        return value
    return _wrong("That value does not fit.")
