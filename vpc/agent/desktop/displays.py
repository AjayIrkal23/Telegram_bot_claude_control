"""Mutter's DisplayConfig, over busctl: what the monitors are now, and one call that lays them out. A layout is a list
of logical monitors, {x, y, scale, transform, primary, monitors: [{connector, mode}]}; what is not in it is off."""
import json

from ...screen.monitors import _name as monitor_name
from ..context import VpcError

DEST = ("org.gnome.Mutter.DisplayConfig", "/org/gnome/Mutter/DisplayConfig", "org.gnome.Mutter.DisplayConfig")
_CALL = ["busctl", "--user", "--json=short", "call", *DEST]
VERIFY, TEMPORARY = 0, 1            # persistent (2) is never used: it asks on the PC's screen and goes back after 20 s


async def state(ctx, env: dict):
    """[serial, monitors, logical monitors, properties], or None when nobody is logged in."""
    rc, out, _ = await ctx.run([*_CALL, "GetCurrentState"], timeout=10, env=env)
    return json.loads(out)["data"] if rc == 0 else None


def _plain(value):
    return value["data"] if isinstance(value, dict) and "data" in value else value


def modes(data) -> dict:
    """connector -> {mode id: mode as the app sees it}"""
    return {spec[0]: {m[0]: {"id": m[0], "w": m[1], "h": m[2], "hz": round(m[3], 3), "scales": m[5]} for m in found}
            for spec, found, _ in data[1]}


def rows(data) -> dict:
    """The data of the topic `displays` (contracts 10.4)."""
    _, monitors, logical, props = data
    at = {}
    for x, y, scale, transform, primary, members, *_ in logical:
        for number, member in enumerate(members):
            at[member[0]] = {"x": x, "y": y, "scale": scale, "transform": transform, "primary": bool(primary),
                             **({"mirror_of": members[0][0]} if number else {})}
    known = modes(data)
    found = []
    for spec, all_modes, about in monitors:
        connector, current = spec[0], next((m for m in all_modes if _plain(m[6].get("is-current"))), None)
        preferred = next((m for m in all_modes if _plain(m[6].get("is-preferred"))), None)
        place = at.get(connector)
        found.append({
            "connector": connector, "vendor": spec[1], "product": spec[2], "serial": spec[3],
            "name": monitor_name(spec, about), "modes": list(known[connector].values()),
            "mode": (current or preferred or (all_modes[0] if all_modes else [None]))[0],
            "enabled": bool(place and current),
            **(place or {"x": 0, "y": 0, "scale": 1.0, "transform": 0, "primary": False})})
    return {"serial": data[0], "monitors": found, "layout_mode": _plain(props.get("layout-mode")) or 1}


def current(data) -> list[dict]:
    """The layout that holds now, so that it can be put back."""
    running = {spec[0]: next((m[0] for m in all_modes if _plain(m[6].get("is-current"))), None)
               for spec, all_modes, _ in data[1]}
    return [{"x": x, "y": y, "scale": scale, "transform": transform, "primary": bool(primary),
             "monitors": [{"connector": m[0], "mode": running[m[0]]} for m in members if running.get(m[0])]}
            for x, y, scale, transform, primary, members, *_ in data[2]]


async def configure(ctx, env: dict, serial: int, method: int, layout: list[dict]) -> None:
    """ApplyMonitorsConfig with this layout; raises with Mutter's own words."""
    args = [str(serial), str(method), str(len(layout))]
    for one in layout:
        args += [str(one["x"]), str(one["y"]), repr(float(one["scale"])), str(one["transform"]),
                 "true" if one["primary"] else "false", str(len(one["monitors"]))]
        for member in one["monitors"]:
            args += [member["connector"], member["mode"], "0"]
    rc, _, err = await ctx.run([*_CALL, "ApplyMonitorsConfig", "uua(iiduba(ssa{sv}))a{sv}", *args, "0"], timeout=20,
                               env=env)
    if rc != 0:
        line = err.strip().splitlines()[-1].removeprefix("Call failed: ")[:200] if err.strip() else ""
        raise VpcError("failed", line or "The display settings were refused.")
