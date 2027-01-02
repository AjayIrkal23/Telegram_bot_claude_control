"""Readers of the rows that are more than one key: the look, the dock, the keyboard, the lists of programs."""
import asyncio

from . import apps, displays, gs, probe, themes
from .read import Look, generic, ok, options, pretty
from .row import Row

WARTY = {"wartybrown": "Brown", "": "Orange"}


def _swatch(variant: str) -> str:
    return WARTY.get(variant, pretty(variant))


async def style(look: Look, row: Row, got: list) -> dict:
    view = generic(row, got[:1])
    return view | {"value": "prefer-dark" if got[0].get("value") == "prefer-dark" else "default"}


async def accent(look: Look, row: Row, got: list) -> dict | None:
    """Only where GNOME has an accent colour of its own; elsewhere `accent.g` stands for it."""
    if not got[0]["ok"]:
        return None
    return generic(row, got[:1])


async def accent_g(look: Look, row: Row, got: list) -> dict | None:
    if got[2]["ok"] or not got[0]["ok"]:            # this GNOME has the colour of its own
        return None
    colour = themes.variant_of(got[0]["value"])
    found = await asyncio.to_thread(themes.variants)
    view = {"value": colour, "options": options((one, _swatch(one)) for one in found)}
    if colour is None:
        view |= {"value": got[0]["value"], "options": options([(got[0]["value"], got[0]["value"])] + [
            (one, _swatch(one)) for one in found])}
    return view


async def wallpaper(look: Look, row: Row, got: list) -> dict:
    found = await asyncio.to_thread(themes.pictures, look.env)
    value = themes.path_of(ok(got)[0]["value"])
    listed = found if value in [path for path, _ in found] else [(value, value.rsplit("/", 1)[-1]), *found]
    return {"value": value, "options": options(listed)}


async def extension(look: Look, row: Row, got: list) -> dict:
    async def listed(*more):
        out = await probe.output(look.ctx, ["gnome-extensions", "list", *more], look.env)
        return None if out is None else set(out.split())
    installed, enabled = await asyncio.gather(look.once("extensions", listed),
                                              look.once("enabled", lambda: listed("--enabled")))
    if installed is None or enabled is None:
        return {"absent": f"Nobody is logged in at {look.pc}."}
    if row.arg not in installed:
        return {"absent": f"It is not installed on {look.pc}."}
    return {"value": row.arg in enabled}


async def connectors(look: Look) -> list[str]:
    data = await look.once("displays", lambda: displays.state(look.ctx, look.env))
    return [one["connector"] for one in displays.rows(data)["monitors"]] if data else []


async def screens(look: Look, row: Row, got: list) -> dict:
    everywhere, one = got
    if not everywhere["ok"]:
        return {"absent": f"{look.pc} does not have this setting."}
    value = "all" if everywhere["value"] else (one.get("value") or "primary")
    found = await connectors(look)
    # "primary" always: the dock's own default has to be there to go back to
    listed = [("all", "Every monitor"), ("primary", "The main monitor")] + [(name, name) for name in found]
    if value not in [v for v, _ in listed]:
        listed.append((value, value))
    return {"value": value, "options": options(listed)}


async def installed(look: Look) -> list[dict]:
    return await look.once("apps", lambda: apps.listed(look.ctx, look.env))


async def apps_list(look: Look, row: Row, got: list) -> dict:
    """A list of programs; what it names that is not installed stays in it and can be taken out."""
    found = await installed(look)
    value = ok(got)[0]["value"]
    names = [(one["id"], one["name"]) for one in found]
    names += [(one, one) for one in value if one not in [i for i, _ in names]]
    return {"value": value, "options": options(names)}


async def sources(look: Look, row: Row, got: list) -> dict:
    value = [name if kind == "xkb" else f"{kind}:{name}" for kind, name in ok(got)[0]["value"]]
    found = await asyncio.to_thread(themes.layouts)
    known = {code for code, _ in found}
    return {"value": value, "options": options(found + [(one, one) for one in value if one not in known])}


async def xkb(look: Look, row: Row, got: list) -> dict:
    value = ok(got)[0]["value"]
    found = await asyncio.to_thread(themes.extra_options)
    known = {code for code, _ in found}
    return {"value": value, "options": options(found + [(one, one) for one in value if one not in known])}


async def default_app(look: Look, row: Row, got: list) -> dict:
    from .rows_system import MIME
    found = await look.once("types", lambda: gs.helper(look.ctx, "apps.py", {"op": "types", "kinds": MIME}, look.env))
    names = {one["id"]: one["name"] for one in await installed(look)}
    kind = found[row.arg]
    listed = [(one, names.get(one, one)) for one in kind["apps"]]
    if kind["default"] and kind["default"] not in kind["apps"]:
        listed.append((kind["default"], names.get(kind["default"], kind["default"])))
    if not listed:
        return {"absent": f"{look.pc} has no app for this."}
    return {"value": kind["default"], "options": options(listed)}


READERS = {"style": style, "accent": accent, "accent_g": accent_g, "wallpaper": wallpaper, "extension": extension,
           "screens": screens, "apps_list": apps_list, "sources": sources, "xkb": xkb,
           "default_app": default_app}
