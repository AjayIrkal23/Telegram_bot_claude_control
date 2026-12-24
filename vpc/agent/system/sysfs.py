"""Reading /proc and /sys. The two folders stand here, so that a test can put trees of its own in their place. A file
that is not there or cannot be read gives the default: one missing figure must not cost the others."""
import os

PROC, SYS = "/proc", "/sys"


def proc(*parts) -> str:
    return os.path.join(PROC, *map(str, parts))


def under_sys(*parts) -> str:
    return os.path.join(SYS, *map(str, parts))


def text(path: str, default=None):
    try:
        with open(path, encoding="utf-8", errors="replace") as file:
            return file.read().strip()
    except OSError:
        return default


def number(path: str, default=None):
    try:
        return int(text(path, ""))
    except ValueError:
        return default


def listing(path: str) -> list[str]:
    try:
        return sorted(os.listdir(path))
    except OSError:
        return []


def hwmons(base: str | None = None) -> list[tuple[str, str]]:
    """(folder, name) of every sensor chip. Their numbers move from boot to boot, their names do not."""
    base = base or under_sys("class/hwmon")
    return [(os.path.join(base, entry), text(os.path.join(base, entry, "name"), "")) for entry in listing(base)]


def degrees(folder: str) -> list[tuple[str, float]]:
    """(label, °C) of one chip."""
    found = []
    for entry in listing(folder):
        if entry.startswith("temp") and entry.endswith("_input"):
            value = number(os.path.join(folder, entry))
            if value is not None:
                label = text(os.path.join(folder, entry[:-6] + "_label"), "")
                found.append((label, round(value / 1000, 1)))
    return found
