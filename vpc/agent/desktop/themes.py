"""Ubuntu's Yaru theme and its colour variants, the background pictures and the keyboard layouts: what this PC has on
its disk, so that a choice never names something that is not there."""
import os
import re
import xml.etree.ElementTree as ET
from pathlib import Path
from urllib.parse import unquote

THEMES = Path("/usr/share/themes")
BACKGROUNDS = Path("/usr/share/backgrounds")
XKB = Path("/usr/share/X11/xkb/rules/evdev.xml")
PICTURES = (".jpg", ".jpeg", ".png", ".webp", ".svg", ".jxl")
# GNOME's accent colours and the Yaru variant that goes with each; "" is Yaru itself (orange)
ACCENT = {"blue": "blue", "teal": "prussiangreen", "green": "olive", "yellow": "yellow", "orange": "", "red": "red",
          "pink": "magenta", "purple": "purple", "slate": "sage", "brown": "wartybrown"}
_YARU = re.compile(r"Yaru(?:-([a-z]+))?")


def variants() -> list[str]:
    """The colour names of the installed Yaru themes, "" for the plain one."""
    found = []
    for folder in sorted(THEMES.iterdir()) if THEMES.is_dir() else []:
        match = _YARU.fullmatch(folder.name.removesuffix("-dark"))
        name = (match.group(1) or "") if match else None
        if name is not None and name not in ("dark", "hdpi", "xhdpi") and name not in found:
            found.append(name)
    return found


def variant_of(theme: str) -> str | None:
    """The colour of a Yaru theme's name, None for another theme."""
    match = _YARU.fullmatch(theme.removesuffix("-dark"))
    return (match.group(1) or "") if match else None


def theme_name(variant: str, dark: bool) -> str:
    return "Yaru" + (f"-{variant}" if variant else "") + ("-dark" if dark else "")


def pictures(env: dict) -> list[tuple[str, str]]:
    """(path, name) of the background pictures, his own first."""
    own = Path(env.get("XDG_DATA_HOME") or Path(env.get("HOME") or os.path.expanduser("~"), ".local/share"))
    found = []
    for folder in (own / "backgrounds", BACKGROUNDS):
        for path in sorted(folder.rglob("*")) if folder.is_dir() else []:
            if path.suffix.lower() in PICTURES and len(found) < 150:
                found.append((str(path), path.stem.replace("_", " ").replace("-", " ")[:60]))
    return found


def path_of(uri: str) -> str:
    return unquote(uri.removeprefix("file://")) if uri.startswith("file://") else uri


def layouts() -> list[tuple[str, str]]:
    """("us", "English (US)"), ("us+dvorak", "English (Dvorak)") …"""
    tree = ET.parse(XKB)
    found = []
    for layout in tree.iterfind(".//layoutList/layout"):
        name, text = layout.findtext("configItem/name"), layout.findtext("configItem/description")
        found.append((name, text))
        found += [(f"{name}+{variant.findtext('configItem/name')}", variant.findtext("configItem/description"))
                  for variant in layout.iterfind("variantList/variant")]
    return found


def extra_options() -> list[tuple[str, str]]:
    """("compose:ralt", "Compose key: Right Alt") …"""
    tree = ET.parse(XKB)
    found = []
    for group in tree.iterfind(".//optionList/group"):
        head = group.findtext("configItem/description") or ""
        found += [(one.findtext("configItem/name"), f"{head}: {one.findtext('configItem/description')}")
                  for one in group.iterfind("option")]
    return found
