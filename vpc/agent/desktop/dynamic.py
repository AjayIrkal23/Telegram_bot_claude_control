"""Rows that depend on what is on this PC: every keyboard shortcut of its GNOME, the notifications of each program that
has sent one, and the colour profiles of each device."""
from . import apps, color, gs
from .row import Row, key

SHORTCUTS = {"wm": "org.gnome.desktop.wm.keybindings", "shell": "org.gnome.shell.keybindings",
             "mutter": "org.gnome.mutter.keybindings", "wayland": "org.gnome.mutter.wayland.keybindings",
             "mk": "org.gnome.settings-daemon.plugins.media-keys"}
APPLICATION = "org.gnome.desktop.notifications.application"
PARTS = (("enable", "enable", "notifications"), ("sound", "enable-sound-alerts", "sound"),
         ("banners", "show-banners", "pop-ups"), ("expand", "force-expanded", "shown in full"),
         ("lock", "show-in-lock-screen", "on the lock screen"),
         ("details", "details-in-lock-screen", "text on the lock screen"))


async def shortcut_rows(ctx, env: dict) -> list[Row]:
    """One row for each list of keys of the shortcut schemas that this GNOME has."""
    results = await gs.batch(ctx, [{"op": "keys", "schema": schema} for schema in SHORTCUTS.values()], env)
    rows = []
    for (short, schema), found in zip(SHORTCUTS.items(), results):
        for one in found.get("keys", []):
            name = one["key"]
            if one["type"] != "as" or name == "custom-keybindings" or name.endswith("-static"):
                continue
            label = one["summary"] or name.replace("-", " ").capitalize()
            rows.append(Row(f"shortcuts.{short}.{name}", "keyboard", label[:80], "list", ((schema, name, None),),
                            via="shortcut", words=f"keyboard shortcut {name.replace('-', ' ')}", tap=True))
    return rows


def _label(name: str, words: str) -> str:
    """At most 80 characters: a long name loses its end, never the words that say which setting this is."""
    room = 80 - len(words) - 2
    return f"{name if len(name) <= room else name[:room - 1].rstrip() + '…'}: {words}"


def _app_path(child: str) -> str:
    return f"/org/gnome/desktop/notifications/application/{child}/"


async def app_rows(ctx, env: dict) -> list[Row]:
    children, = await gs.batch(ctx, [gs.op("read", key("nt:application-children"))], env)
    if not children["ok"]:
        return []
    ids = [c for c in children["value"] if c.replace("-", "").isalnum()][:200]
    names = {one["id"].lower(): one["name"] for one in await apps.listed(ctx, env)}
    own = await gs.batch(ctx, [gs.op("read", (APPLICATION, "application-id", _app_path(c))) for c in ids], env)
    rows = []
    for child, found in zip(ids, own):
        desktop = str(found.get("value") or "")
        name = names.get(desktop.lower()) or desktop.removesuffix(".desktop") or child
        rows += [Row(f"app.{child}.{short}", "notifications", _label(name, words), "toggle",
                     ((APPLICATION, setting, _app_path(child)),), words=f"notifications {name}")
                 for short, setting, words in PARTS]
    return rows


async def color_rows(ctx, env: dict) -> list[Row]:
    """A choice of the default profile and a switch for each device; their values come with them."""
    rows = []
    for n, one in enumerate(await color.devices(ctx, env)):
        profiles = [{"v": path, "label": title} for path, title in one["profiles"]]
        if profiles:
            carried = {"value": profiles[0]["v"], "options": profiles}
            rows.append(Row(f"color.{n}", "color", _label(one["name"], "profile"), "choice", via="carried",
                            act={"id": "color.set", "arg": "profile", "args": {"device": one["path"]}},
                            arg=carried, words=f"colour profile {one['name']}"))
        rows.append(Row(f"color.{n}.on", "color", _label(one["name"], "colour management"), "toggle", via="carried",
                        act={"id": "color.set", "arg": "enabled", "args": {"device": one["path"]}},
                        arg={"value": one["enabled"]}, words=f"colour {one['name']}"))
    return rows


FOR_PANEL = {"keyboard": shortcut_rows, "notifications": app_rows, "color": color_rows}
