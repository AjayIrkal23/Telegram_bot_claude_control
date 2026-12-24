"""`display.apply` with its way back, and the topic `displays`. The stream also tells the page when a value of the panel
that it shows was changed, at the PC or from elsewhere, so that what is on the screen is what holds."""
import asyncio
import hashlib
import json
import logging
import os
import time
from pathlib import Path

from ..areas.settings import READERS, rows_of
from ..areas.settings_rows import ROWS
from ..context import VpcError
from . import displays, gs, layout, monitorsxml, read
from .row import key

log = logging.getLogger("vpc.agent")
WAIT = 60
LOOK = 1                                # seconds between two looks
AGAIN = 10                              # seconds after which the rows are read again although dconf has not moved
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
        monitorsxml.write(str(_config(now)), await _state(ctx, now), wanted)
    return {"change": await ctx.guard("rev-a", "Display settings", WAIT, save, put, restore, keep)}


# ---- the topic

def _config(env: dict) -> Path:
    return Path(env.get("XDG_CONFIG_HOME") or Path(env.get("HOME") or os.path.expanduser("~"), ".config"))


def _stamp(env: dict) -> int:
    """Changes whenever a GSettings key does: dconf's file, or the keyfile of the tests."""
    for name in ("dconf/user", "glib-2.0/settings/keyfile"):
        try:
            return (_config(env) / name).stat().st_mtime_ns
        except OSError:
            continue
    return 0


class Seen:
    """Night light, Do not disturb and a mark of the panel's values. Read when dconf's file moves, and every `AGAIN`
    seconds, because extensions, units, power mode and accounts are no GSettings keys."""

    def __init__(self, panel: str | None):
        self.panel, self.stamp, self.at, self.found = panel, None, 0.0, {}

    async def look(self, ctx, env: dict) -> dict:
        stamp, now = _stamp(env), time.monotonic()
        if stamp != self.stamp or now - self.at >= AGAIN:
            night, dnd = await gs.batch(ctx, [gs.op("read", NIGHT), gs.op("read", DND)], env)
            self.found = {"night": night.get("value"), "dnd": None if not dnd["ok"] else not dnd["value"],
                          "settings_rev": await self._mark(ctx, env) if self.panel else None}
            self.stamp, self.at = stamp, now
        return self.found

    async def _mark(self, ctx, env: dict) -> str:
        rows = await read.views(ctx, await rows_of(ctx, env, self.panel), READERS, env)
        values = [(one["id"], one["value"], one.get("absent")) for one in rows]
        return hashlib.sha256(json.dumps(values).encode()).hexdigest()[:16]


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
