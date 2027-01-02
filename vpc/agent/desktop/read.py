"""From rows as data to what the app shows (contracts 10.5): the value that holds now, the options of this PC, and
`absent` with the reason where this PC lacks it. A row that does not apply here at all is left out."""
import asyncio
import logging

from . import gs
from .row import Row

log = logging.getLogger("vpc.agent")


class Look:
    """One reading of one panel: the desktop's environment once, and each probe once."""

    def __init__(self, ctx, env: dict):
        self.ctx, self.env, self.pc, self.shared = ctx, env, ctx.pc, ctx.app.shared
        self._seen: dict = {}

    async def once(self, name, make):
        if name not in self._seen:
            self._seen[name] = asyncio.ensure_future(make())
        return await self._seen[name]


def pretty(value) -> str:
    text = str(value).replace("-", " ").replace("_", " ").strip()
    if text.isupper() and text.replace(" ", "").isalpha():     # "TOP" of the dock: a word, not a shout
        text = text.lower()
    return text[:1].upper() + text[1:] if text else "None"


def ok(got: list) -> list:
    return [one for one in got if one["ok"]]


def options(pairs) -> list:
    return [{"v": value, "label": label} for value, label in pairs]


def choices_of(row: Row, found: dict) -> list:
    """The row's own words, without what this version of GNOME does not know; else the schema's choices."""
    known = found.get("choices")
    if row.options:
        return options((v, label) for v, label in row.options if known is None or v in known)
    return options((one, pretty(one)) for one in known or [])


def generic(row: Row, got: list) -> dict:
    found = ok(got)[0]
    value = found["value"]
    if row.invert:
        value = not value
    view = {"value": value}
    if row.kind == "choice" or row.kind == "list" and row.options:
        view["options"] = choices_of(row, found)
    low, high = found.get("range") or (None, None)
    if row.kind in ("slider", "number") and low is not None:
        view["min"] = row.lo if row.lo is not None else low
        view["max"] = row.hi if row.hi is not None else high
    return view


async def _generic(look: Look, row: Row, got: list) -> dict:
    return generic(row, got)


def _base(row: Row, pc: str) -> dict:
    view = {"id": row.id, "label": row.label.replace("{pc}", pc), "kind": row.kind, "value": None}
    for name, found in (("hint", row.hint), ("unit", row.unit), ("rev", row.rev), ("tap", row.tap), ("act", row.act)):
        if found:
            view[name] = found
    for name, found in (("min", row.lo), ("max", row.hi), ("step", row.step)):
        if found is not None:
            view[name] = found
    if not row.keys and not row.act and row.kind not in ("action", "info"):
        view["default"] = False             # no key holds one: `settings.reset` would refuse
    return view


async def view(look: Look, row: Row, got: list, readers: dict) -> dict | None:
    out = _base(row, look.pc)
    found = ok(got)
    if row.keys and look.ctx.app.dispatch.caps.get("gnome") is False:     # a server may have the keys all the same
        return out | {"absent": f"{look.pc} has no desktop."}
    if row.keys and not found:
        return out | {"absent": f"{look.pc} does not have this setting."}
    more = await readers.get(row.via, _generic)(look, row, got)
    if more is None:
        return None
    out |= more
    if found and not found[0].get("writable", True):
        out.setdefault("absent", "This setting is locked on this PC.")
    if out["kind"] == "choice" and not out.get("absent") and out["value"] is not None:
        listed = out.setdefault("options", choices_of(row, found[0] if found else {}))
        if out["value"] not in [one["v"] for one in listed]:
            listed.append({"v": out["value"], "label": pretty(out["value"])})      # set at the PC to something else
    if out.get("absent"):
        out["value"] = None
    return out


async def _guarded(look: Look, row: Row, got: list, readers: dict) -> dict | None:
    """One row that cannot be read (a program that hangs or says something new) leaves the rest of its panel."""
    try:
        return await view(look, row, got, readers)
    except Exception:
        log.exception("the row %s cannot be read", row.id)
        return _base(row, look.pc) | {"absent": f"This cannot be read on {look.pc} right now."}


async def views(ctx, rows: list[Row], readers: dict, env: dict | None = None) -> list[dict]:
    env = env or await ctx.env()
    results = iter(await gs.batch(ctx, [gs.op("read", one) for row in rows for one in row.keys], env))
    got = [[next(results) for _ in row.keys] for row in rows]
    look = Look(ctx, env)
    found = await asyncio.gather(*(_guarded(look, row, one, readers) for row, one in zip(rows, got)))
    return [one for one in found if one is not None]
