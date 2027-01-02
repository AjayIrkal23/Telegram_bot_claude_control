"""The settings of the desktop: `settings.list`, `.index`, `.set` and `.reset`. The rows are data (settings_rows.py);
a value is read when it is asked for and read back after it is written."""
import asyncio
import json
import weakref

from ..context import VpcError
from ..desktop import custom, gs, read, read_info, read_look, read_system, write
from ..desktop.check import fits
from ..desktop.dynamic import FOR_PANEL
from .settings_rows import ROWS

WAIT = 60                                       # seconds until a `rev` row goes back by itself
_turns: weakref.WeakKeyDictionary = weakref.WeakKeyDictionary()       # app -> the lock of its changes


async def _carried(look, row, got) -> dict:
    return dict(row.arg)


READERS = {**read_look.READERS, **read_system.READERS, **read_info.READERS, "custom": custom.read,
           "carried": _carried}


async def rows_of(ctx, env: dict, panel: str) -> list:
    more = FOR_PANEL.get(panel)
    return [row for row in ROWS if row.panel == panel] + (await more(ctx, env) if more else [])


async def listing(ctx, args: dict) -> list:
    env = await ctx.env()
    return await read.views(ctx, await rows_of(ctx, env, args["panel"]), READERS, env)


async def index(ctx, args: dict) -> list:
    """Every row, also one that this PC lacks: he still finds it, with the reason."""
    env = await ctx.env()
    found = list(ROWS)
    for panel in ("keyboard", "notifications"):
        found += await FOR_PANEL[panel](ctx, env)
    return [{"id": row.id, "label": row.label, "panel": row.panel, "words": row.words} for row in found]


async def _find(ctx, env: dict, row_id: str):
    panel = {"shortcuts.": "keyboard", "app.": "notifications"}.get(row_id.split(".")[0] + ".")
    rows = await FOR_PANEL[panel](ctx, env) if panel else ROWS
    row = next((one for one in rows if one.id == row_id), None)
    if row is None:
        raise VpcError("not_found", "There is no such setting.")
    return row


async def _now(ctx, env: dict, row) -> tuple[dict, list]:
    """The row as it is now, and what GSettings holds for its keys. Refuses what cannot be written here."""
    got = await gs.batch(ctx, [gs.op("read", one) for one in row.keys], env)
    view = await read.view(read.Look(ctx, env), row, got, READERS)
    if view is None:
        raise VpcError("not_supported", f"{ctx.pc} does not have this setting.")
    if view.get("absent"):
        raise VpcError("not_supported", view["absent"])
    if row.act or row.kind == "info":
        raise VpcError("bad_args", "This one is not changed as a setting.")
    return view, got


async def _change(ctx, env: dict, row, ops: list, got: list) -> dict | None:
    """Writes at once, or, for a row marked `rev`, with a way back after 60 s."""
    if not row.rev:
        await write.apply(ctx, env, ops)
        return None

    async def save():
        return write.backup(row, got)

    async def apply():
        await write.apply(ctx, env, ops)
    return {"change": await ctx.guard("rev-a", row.label, WAIT, save, apply, write.restore)}


def _turn(ctx) -> asyncio.Lock:
    """One change at a time: each reads, writes and reads back, and a second one in between would make the first look
    refused, or mix two lists of shortcuts."""
    return _turns.setdefault(ctx.app, asyncio.Lock())


async def set_(ctx, args: dict) -> dict | None:
    async with _turn(ctx):
        env = await ctx.env()
        row = await _find(ctx, env, args["id"])
        try:
            value = json.loads(args["value"])
        except (ValueError, RecursionError):
            raise VpcError("bad_args", "The value cannot be read.") from None
        view, got = await _now(ctx, env, row)
        value = fits(row, view, value, next((one.get("type") for one in got if one["ok"]), None))
        writer = write.WRITERS.get(row.via, write.plain)
        ops = await writer(write.Job(ctx, env, row, value, got))
        return await _change(ctx, env, row, ops, got) if ops else None


async def reset(ctx, args: dict) -> dict | None:
    async with _turn(ctx):
        env = await ctx.env()
        row = await _find(ctx, env, args["id"])
        _, got = await _now(ctx, env, row)
        ops = await write.defaults(ctx, env, row, got)
        if not ops:
            raise VpcError("bad_args", "This one has no default to go back to.")
        return await _change(ctx, env, row, ops, got)


HANDLERS = {"settings.list": listing, "settings.index": index, "settings.set": set_, "settings.reset": reset}
