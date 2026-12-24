"""Rows of the panels `appearance` and `dock` (contracts 10.5)."""
from .row import choices, make

a = make("appearance", "look appearance theme")
k = make("dock", "dock taskbar launcher")


def _ext(row_id: str, label: str, uuid: str, words: str, **more):
    return k(row_id, label, "toggle", words=words, via="extension", arg=uuid, **more)


ROWS = [
    a("style", "Style", "choice", ("di:color-scheme", "di:gtk-theme"), "dark mode light night", via="style",
      options=choices(("default", "Light"), ("prefer-dark", "Dark"))),
    a("accent", "Accent colour", "choice", ("di:accent-color", "di:gtk-theme", "di:icon-theme"), "highlight color",
      via="accent"),
    a("accent.g", "Accent colour", "choice", ("di:gtk-theme", "di:icon-theme", "di:accent-color"), "highlight color",
      via="accent_g"),
    a("wallpaper", "Background picture", "choice", ("bg:picture-uri", "bg:picture-uri-dark"),
      "wallpaper image desktop background", via="wallpaper"),
    a("wallpaper.mode", "Picture fit", "choice", "bg:picture-options", "wallpaper zoom stretch centre"),

    _ext("icons", "Desktop icons", "ding@rastersoft.com", "icons on desktop"),
    k("dg.size", "Desktop icon size", "choice", "dg:icon-size", "icons"),
    k("dg.corner", "Where new icons go", "choice", "dg:start-corner", "icons corner"),
    k("dg.home", "Home folder on the desktop", "toggle", "dg:show-home", "icons"),
    _ext("dock", "Dock", "ubuntu-dock@ubuntu.com", "taskbar on off", tap=True),
    k("dock.autohide", "Hide when a window covers it", "toggle", "dk:dock-fixed", "autohide", invert=True),
    k("dock.panel", "Stretch to the whole edge", "toggle", "dk:extend-height", "panel mode extend"),
    k("dock.size", "Icon size", "slider", "dk:dash-max-icon-size", "dock icons", lo=16, hi=64, step=1, unit="px"),
    k("dock.screens", "Show on", "choice", ("dk:multi-monitor", "dk:preferred-monitor-by-connector"),
      "dock monitor display", via="screens"),
    k("dock.side", "Position", "choice", "dk:dock-position", "dock side left bottom right",
      options=choices(("LEFT", "Left"), ("BOTTOM", "Bottom"), ("RIGHT", "Right"))),
    k("dock.mounts", "Drives in the dock", "toggle", "dk:show-mounts", "usb volumes"),
    k("dock.mounted", "Only drives that are mounted", "toggle", "dk:show-mounts-only-mounted", "volumes"),
    k("dock.network", "Network drives in the dock", "toggle", "dk:show-mounts-network", "volumes"),
    k("dock.trash", "Trash in the dock", "toggle", "dk:show-trash", "bin"),
    _ext("tiling", "Tiling assistant", "tiling-assistant@ubuntu.com", "tile quarters snap windows"),
    k("tiling.popup", "Suggest the other window after tiling", "toggle", "ta:enable-tiling-popup", "tile snap"),
    k("tiling.groups", "Tile groups", "toggle", "ta:disable-tile-groups", "tile snap", invert=True),
    k("pinned", "Pinned apps", "list", "shell:favorite-apps", "favourites pin apps", via="apps_list"),
]
