"""The monitors of a PC as the rows of the topic `monitors` (contracts 10.4): out of Mutter's DisplayConfig, or out of
`xrandr --listmonitors` where there is no Mutter. Used by the agent and by the child, so that both mean the same one."""
import re

MAKERS = {"ACI": "ASUS", "ACR": "Acer", "AOC": "AOC", "APP": "Apple", "AUS": "ASUS", "BNQ": "BenQ", "DEL": "Dell",
          "EIZ": "EIZO", "GSM": "LG", "HPN": "HP", "HWP": "HP", "IVM": "iiyama", "LEN": "Lenovo", "MSI": "MSI",
          "PHL": "Philips", "SAM": "Samsung", "SNY": "Sony", "TCL": "TCL", "VSC": "ViewSonic", "XMI": "Xiaomi"}
SIDEWAYS = (1, 3, 5, 7)                         # turned by 90 or 270 degrees
LISTED = re.compile(r"^\s*\d+:\s+\+?(\*?)(\S+)\s+(\d+)/\d+x(\d+)/\d+\+(-?\d+)\+(-?\d+)", re.M)  # no +: set by hand


def _plain(value):
    """busctl writes a variant as {"type", "data"}, gi has unpacked it already."""
    return value["data"] if isinstance(value, dict) and set(value) == {"type", "data"} else value


def _name(spec, about: dict) -> str:
    if _plain(about.get("is-builtin")):
        return "Built-in"
    shown = re.sub(r"\s*[\d.]+[\"″]$", "", str(_plain(about.get("display-name")) or ""))
    return MAKERS.get(spec[1]) or shown or spec[0]


def from_mutter(state) -> list[dict]:
    """state: the answer of GetCurrentState. x, y, w, h are places on the desk, not pixels of the picture."""
    _, monitors, logical, about = state[:4]
    found = {tuple(spec)[0]: (spec, modes, more) for spec, modes, more in monitors}
    physical = _plain(about.get("layout-mode")) == 2
    rows = []
    for x, y, scale, turned, primary, parts, *_ in logical:
        spec, modes, more = found[parts[0][0]]
        mode = next((one for one in modes if _plain(one[6].get("is-current"))), None)
        if mode is None:
            continue
        size = [mode[2], mode[1]] if turned in SIDEWAYS else [mode[1], mode[2]]
        wide, high = size if physical else (round(one / scale) for one in size)
        rows.append({"id": spec[0], "name": _name(spec, more), "x": x, "y": y, "w": wide, "h": high,
                     "primary": bool(primary)})
    return _named(rows)


def refresh(state, monitor: str) -> int:
    """Pictures a second of a monitor, in whole numbers. Mutter refuses a stream that asks for more."""
    for spec, modes, _ in state[1]:
        for mode in modes:
            if spec[0] == monitor and _plain(mode[6].get("is-current")):
                return max(1, int(mode[3]))
    return 30


def from_xrandr(text: str) -> list[dict]:
    """Only what `--listmonitors` names: the X screen may be wider than its monitors and holds rubbish there."""
    return _named([{"id": name, "name": name, "x": int(x), "y": int(y), "w": int(w), "h": int(h),
                    "primary": bool(first)} for first, name, w, h, x, y in LISTED.findall(text)])


def _named(rows: list[dict]) -> list[dict]:
    """From left to right; two of the same name also show where they are plugged in."""
    names = [row["name"] for row in rows]
    for row in rows:
        if names.count(row["name"]) > 1 and row["name"] != row["id"]:
            row["name"] += f" ({row['id']})"
    return sorted(rows, key=lambda row: (row["x"], row["y"]))
