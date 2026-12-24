"""`display.apply` with its way back, and the topic `displays`. The stream also tells the page when a setting of the
panel that it shows was changed, at the PC or from elsewhere, so that what is on the screen is what holds."""
import asyncio
import hashlib
import json
import logging
import os
from pathlib import Path

from ..areas.settings_rows import ROWS
from ..context import VpcError
from . import custom, displays, gs, layout, monitorsxml
from .dynamic import FOR_PANEL
from .row import key

log = logging.getLogger("vpc.agent")
WAIT = 60
LOOK = 2                                                        # seconds between two looks
NOBODY = "Nobody is logged in at {pc}."
NIGHT, DND = key("co:night-light-enabled"), key("nt:show-banners")


async def _state(ctx, env: dict):
    data = await displays.state(ctx, env)
    if data is None:
        raise VpcError("not_supported", NOBODY.format(pc=ctx.pc))
    return data


async def _put(ctx, env: dict, wanted: list) -> None:
    """With the serial of this moment; a monitor that was unplugged is left out."""
    data = await _state(ctx, env)
    wanted = layout.fitted(data, wanted)
    if wanted:
        await displays.configure(ctx, env, data[0], displays.TEMPORARY, wanted)


async def restore(ctx, saved: dict) -> None:
    await _put(ctx, await ctx.env(), saved["layout"])


async def apply(ctx, args: dict) -> dict:
    env = await ctx.env()
    data = await _state(ctx, env)
    wanted = layout.parse(data, args["layout"])
    try:
        await displays.configure(ctx, env, data[0], displays.VERIFY, wanted)
    except VpcError as error:
        raise VpcError("bad_args", error.msg) from None

    async def save():
        return {"layout": displays.current(await _state(ctx, await ctx.env()))}

    async def put():
        await _put(ctx, await ctx.env(), wanted)

    async def keep():
        now = await ctx.env()
        config = now.get("XDG_CONFIG_HOME") or os.path.join(now.get("HOME") or os.path.expanduser("~"), ".config")
        monitorsxml.write(config, await _state(ctx, now), wanted)
    return {"change": await ctx.guard("rev-a", "Display settings", WAIT, save, put, restore, keep)}


# ---- the topic

def _stamp(env: dict) -> int:
    """Changes whenever any setting does: dconf's file, or the keyfile of the tests."""
    config = Path(env.get("XDG_CONFIG_HOME") or Path(env.get("HOME") or os.path.expanduser("~"), ".config"))
    for name in ("dconf/user", "glib-2.0/settings/keyfile"):
        try:
            return (config / name).stat().st_mtime_ns
        except OSError:
            continue
    return 0


class Seen:
    """What the settings were at the last change of dconf's file: two switches and a mark for the panel."""

    def __init__(self, panel: str | None):
        self.panel, self.stamp, self.found = panel, None, {}

    async def look(self, ctx, env: dict) -> dict:
        stamp = _stamp(env)
        if stamp != self.stamp:
            keys = [NIGHT, DND]
            if self.panel:
                rows = [row for row in ROWS if row.panel == self.panel]
                if self.panel in FOR_PANEL:
                    rows += await FOR_PANEL[self.panel](ctx, env)
                keys += [one for row in rows for one in row.keys]
            got = await gs.batch(ctx, [gs.op("read", one) for one in keys], env)
            night, dnd, *rest = got
            values = [r.get("value") for r in rest]
            if self.panel == "keyboard":            # his own shortcuts stand in keys below the listed one
                listed = next((r.get("value") for k, r in zip(keys[2:], rest) if k[1] == "custom-keybindings"), [])
                values += await custom.entries(ctx, env, listed)
            mark = hashlib.sha256(json.dumps(values).encode()).hexdigest()[:16]
            self.found = {"night": night.get("value"), "dnd": None if not dnd["ok"] else not dnd["value"],
                          "settings_rev": mark if self.panel else None}
            self.stamp = stamp
        return self.found


async def topic_data(ctx, args: dict, seen: Seen) -> dict:
    env = await ctx.env()
    data = await displays.state(ctx, env)
    out = displays.rows(data) if data else {"serial": None, "monitors": [], "layout_mode": 1}
    if ctx.unlocked:                        # settings need the unlock; the monitors do not
        out |= await seen.look(ctx, env)
    return out


async def watch(ctx, args: dict, emit) -> None:
    panel = args.get("panel")
    seen, told = Seen(panel if panel in [row.panel for row in ROWS] else None), None
    while True:
        try:
            out = await topic_data(ctx, args, seen)
        except Exception:
            if told is None:
                raise                           # the page says why it has nothing
            log.warning("the displays cannot be read just now", exc_info=True)
            out = told
        if out != told:
            told = out
            await emit(out)
        await asyncio.sleep(LOOK)
