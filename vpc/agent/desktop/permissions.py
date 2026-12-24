"""What an app may do (ui-settings.md 3): the entries of the portal's permission store and, for a snap, its plugs. Only
an entry that an app has asked for is shown and changed; nothing is made up for it."""
import json
import re

from ..context import VpcError
from . import apps

STORE = ("org.freedesktop.impl.portal.PermissionStore", "/org/freedesktop/impl/portal/PermissionStore",
         "org.freedesktop.impl.portal.PermissionStore")
TABLES = {"background": ("background",), "screenshot": ("screenshot",), "wallpaper": ("wallpaper",),
          "gnome": ("shortcuts-inhibitor",), "devices": ("camera", "microphone", "speakers"),
          "location": ("location",)}
_CALL = ["busctl", "--user", "--json=short", "call", *STORE]
_SNAP = re.compile(r"[a-z0-9]+(?:-[a-z0-9]+)*(?:_[a-z0-9]+)?")


async def _lookup(ctx, env: dict, table: str, entry: str) -> dict:
    """{app: values} of one entry, {} when nobody has asked."""
    rc, out, _ = await ctx.run([*_CALL, "Lookup", "ss", table, entry], env=env, timeout=10)
    try:
        return json.loads(out)["data"][0] if rc == 0 else {}
    except (ValueError, KeyError, IndexError):
        return {}


def _allows(table: str, values: list) -> bool:
    first = values[0] if values else ""
    return first != "NONE" if table == "location" else first in ("yes", "GRANTED")


def _names(app: dict) -> set:
    """How the store may write this program: its desktop id, without the ending, or `snap.<name>`."""
    bare = app["id"].removesuffix(".desktop")
    return {app["id"], bare} | ({f"snap.{app['snap']}"} if app["snap"] else set())


async def _plugs(ctx, snap: str) -> list[dict]:
    if not _SNAP.fullmatch(snap):
        return []
    rc, out, _ = await ctx.run(["snap", "connections", "--", snap], timeout=20)
    found = []
    for line in out.splitlines() if rc == 0 else []:
        words = line.split()
        if len(words) > 2 and words[1].startswith(f"{snap}:") and not words[0].startswith("content"):
            found.append({"snap": snap, "plug": words[1].partition(":")[2], "connected": words[2] != "-"})
    return found


async def permissions(ctx, args: dict) -> dict:
    env = await ctx.env()
    app = next((one for one in await apps.listed(ctx, env) if one["id"] == args["id"]), None)
    if app is None:
        raise VpcError("not_found", "This app is not installed.")
    mine, portal = _names(app), []
    for table, entries in TABLES.items():
        for entry in entries:
            for name, values in (await _lookup(ctx, env, table, entry)).items():
                if name in mine:
                    portal.append({"app": name, "table": table, "id": entry, "allow": _allows(table, values)})
    return {"portal": portal, "snap": await _plugs(ctx, app["snap"]) if app["snap"] else []}


async def permission(ctx, args: dict) -> None:
    table, entry, app, allow = args["table"], args["id"], args["app"], args["allow"]
    if entry not in TABLES[table]:
        raise VpcError("bad_args", "That permission is not known.")
    env = await ctx.env()
    values = (await _lookup(ctx, env, table, entry)).get(app)
    if values is None:
        raise VpcError("not_found", "This app has not asked for that.")
    if table == "location":
        new = ["EXACT" if allow else "NONE", *values[1:2]]
    elif table == "gnome":
        new = ["GRANTED" if allow else "DENIED"]
    else:
        new = ["yes" if allow else "no"]
    rc, _, err = await ctx.run([*_CALL, "SetPermission", "sbssas", table, "false", entry, app, str(len(new)), *new],
                               env=env, timeout=10)
    if rc != 0:
        raise VpcError("failed", err.strip()[:200] or "The permission could not be changed.")
