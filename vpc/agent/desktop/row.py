"""One settings row as data (contracts 10.5). Every schema and key that the app can touch is named in a row; nothing
that comes from the app ever becomes a schema, a key or a command."""
from dataclasses import dataclass

GNOME = "org.gnome.desktop"
SCHEMAS = {
    "di": f"{GNOME}.interface", "ds": f"{GNOME}.session", "sv": f"{GNOME}.screensaver", "pr": f"{GNOME}.privacy",
    "nt": f"{GNOME}.notifications", "wm": f"{GNOME}.wm.preferences", "in": f"{GNOME}.input-sources",
    "kb": f"{GNOME}.peripherals.keyboard", "ms": f"{GNOME}.peripherals.mouse", "ax": f"{GNOME}.a11y",
    "axa": f"{GNOME}.a11y.applications", "axi": f"{GNOME}.a11y.interface", "axk": f"{GNOME}.a11y.keyboard",
    "axm": f"{GNOME}.a11y.mouse", "axz": f"{GNOME}.a11y.magnifier", "bg": f"{GNOME}.background",
    "snd": f"{GNOME}.sound", "mh": f"{GNOME}.media-handling", "sp": f"{GNOME}.search-providers",
    "cal": f"{GNOME}.calendar", "dt": "org.gnome.desktop.datetime", "mu": "org.gnome.mutter",
    "pw": "org.gnome.settings-daemon.plugins.power", "co": "org.gnome.settings-daemon.plugins.color",
    "mk": "org.gnome.settings-daemon.plugins.media-keys", "dk": "org.gnome.shell.extensions.dash-to-dock",
    "dg": "org.gnome.shell.extensions.ding", "ta": "org.gnome.shell.extensions.tiling-assistant",
    "shell": "org.gnome.shell", "switch": "org.gnome.shell.app-switcher", "loc": "org.gnome.system.location",
    "locale": "org.gnome.system.locale", "gtk": "org.gtk.Settings.FileChooser",
    "rdp": f"{GNOME}.remote-desktop.rdp", "vnc": f"{GNOME}.remote-desktop.vnc",
    "tracker": "org.freedesktop.Tracker3.Miner.Files", "screentime": f"{GNOME}.screen-time-limits",
    "breaks": f"{GNOME}.break-reminders", "movement": f"{GNOME}.break-reminders.movement",
    "xw": "org.gnome.mutter.wayland",
}


def key(text: str, path: str | None = None) -> tuple[str, str, str | None]:
    """`di:clock-format` -> (schema, key, path)."""
    schema, _, name = text.partition(":")
    return SCHEMAS.get(schema, schema), name, path


@dataclass(frozen=True)
class Row:
    id: str
    panel: str
    label: str
    kind: str                       # toggle | choice | slider | number | text | list | action | info
    keys: tuple = ()                # ((schema, key, path), …); the first one that exists gives the value
    via: str = "g"                  # which reader and writer
    words: str = ""                 # what he would type to find it
    hint: str = ""
    options: tuple = ()             # ((value, label), …); empty: what the schema or the reader offers
    lo: float | None = None
    hi: float | None = None
    step: float | None = None
    unit: str = ""
    rev: bool = False               # goes back by itself unless kept
    tap: bool = False               # the app asks first
    invert: bool = False            # the switch is on when the key is false
    act: dict | None = None         # changed with an action of the registry, not with settings.set
    arg: str = ""                   # for the reader: an extension, a service, a MIME type


def make(panel: str, words_first: str = ""):
    """Rows of one panel: `r(id, label, kind, "di:key" or ("di:a", "di:b"), words, **more)`."""
    def row(row_id: str, label: str, kind: str, keys="", words: str = "", **more) -> Row:
        keys = (keys,) if isinstance(keys, str) else keys
        found = tuple(key(one) for one in keys if one)
        return Row(row_id, panel, label, kind, found, words=f"{words} {words_first}".strip(), **more)
    return row


def choices(*pairs) -> tuple:
    return tuple(pairs)
