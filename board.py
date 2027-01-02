"""The list of the PCs of a bot, kept by the bot itself: commands of the owner's chat in a language that nobody uses (contracts 26.5).

One entry for each PC, `pc_<id>` with JSON in its description; a PC that was taken off leaves a mark `gone` in its place. What is not an entry
of this PC is written back byte for byte.
"""
from __future__ import annotations

import asyncio
import hashlib
import json
import logging
import os
import platform
import time
from datetime import datetime
from pathlib import Path

from telegram import BotCommand, BotCommandScopeChat
from telegram.error import BadRequest, TelegramError

import book as books
from pcs_list import Entry, order

log = logging.getLogger("claude-rc-bot")
LANG, MOST, LIMIT = "eo", 20, 256
KEEP_GONE = 30 * 86400
LOOK_AGAIN = 6          # seconds after which a mark is looked at again
MACHINE, SETUP = Path("/etc/machine-id"), Path("/etc/vpc/setup.json")
CHANGES = Path(__file__).resolve().parent / "vpc" / "changes.json"
SESSIONS = (Path("/usr/share/xsessions"), Path("/usr/share/wayland-sessions"))
_date: tuple | None = None      # (Telegram's time, the clock, what the clock said then)


class Refused(Exception):
    """Telegram refuses the list as such."""

    code = 400


def seen(date: float, clock) -> None:
    """Telegram's own time, from the `Date` of an answer: moments that two PCs compare must not come from their clocks."""
    global _date
    _date = (date, clock, clock())


def undated() -> bool:
    """Telegram's time has not been read yet."""
    return _date is None


def telegram_time() -> float:
    return time.time() if _date is None else _date[0] + _date[1]() - _date[2]


def _data(row: dict) -> dict | None:
    if not row["command"].startswith("pc_"):
        return None
    try:
        data = json.loads(row["description"])
    except ValueError:
        return None
    return data if isinstance(data, dict) and isinstance(data.get("n"), str) and data["n"] else None


def entries(raw: list[dict]) -> list[Entry]:
    """The PCs of the list in their order; a stranger's line, broken JSON and marks are left out."""
    found = []
    for row in raw:
        if (d := _data(row)) is None or "gone" in d:
            continue
        try:
            found.append(Entry(row["command"][3:], d["n"], str(d.get("h") or ""), str(d.get("s") or "linux"), int(d.get("t") or 0),
                               bool(d.get("o")), bool(d.get("g")), str(d.get("b") or ""), str(d.get("k") or ""), int(d.get("l") or 0),
                               bool(d.get("d", 1))))
        except (TypeError, ValueError, OverflowError):
            continue
    return sorted(found, key=order)[:MOST]


def gone(entries_raw: list[dict]) -> dict[str, int]:
    """id -> the moment of the mark that took that PC off."""
    marks = {}
    for row in entries_raw:
        if (d := _data(row)) and isinstance(d.get("gone"), (int, float)):
            marks[row["command"][3:]] = int(d["gone"])
    return marks


def name_of(raw: list[dict], ident: str) -> str | None:
    return next((d["n"] for row in raw if row["command"] == f"pc_{ident}" and (d := _data(row))), None)


def _json(data: dict) -> str:
    return json.dumps(data, ensure_ascii=False, separators=(",", ":"))


def describe(e: Entry, keep: dict | None = None) -> str:
    """The description of an entry. What does not fit goes in an order that leaves the rest right: keys of a newer build, the address (a cut
    one would be wrong), the build, and only then the end of the name."""
    data = {"n": e.name, "h": e.host, "s": e.system, "t": e.since, "o": int(e.shared), "d": int(e.desktop), "g": int(e.guard),
            "b": e.build, "k": e.token, "l": e.listened}
    for text in (_json({**(keep or {}), **data}), _json(data), _json(data | {"h": ""}), _json(data | {"h": "", "b": ""})):
        if len(text) <= LIMIT:
            return text
    short = data | {"h": "", "b": ""}
    while len(_json(short)) > LIMIT:
        short["n"] = short["n"][:-1]
    return _json(short)


def expired(row: dict) -> bool:
    d = _data(row)
    return bool(d and isinstance(d.get("gone"), (int, float)) and telegram_time() - d["gone"] > KEEP_GONE)


def differs(raw: list[dict], me: Entry) -> bool:
    """Whether this PC has to write: its entry is missing or says something else, or an old mark has to go."""
    row = next((r for r in raw if r["command"] == f"pc_{me.id}"), None)
    old = _data(row) if row else None
    return old is None or "gone" in old or row["description"] != describe(me, old) or any(map(expired, raw))


async def raw(bot, owner: int) -> list[dict] | None:
    """Every line of the list. None: Telegram did not answer."""
    try:
        commands = await bot.get_my_commands(scope=BotCommandScopeChat(owner), language_code=LANG)
    except BadRequest as e:
        raise Refused(str(e)) from None
    except TelegramError as e:
        log.info("the list of the PCs was not read: %s", type(e).__name__)
        return None
    return [{"command": c.command, "description": c.description} for c in commands]


async def _put(bot, owner: int, rows: list[dict]) -> bool:
    try:
        await bot.set_my_commands([BotCommand(r["command"], r["description"]) for r in rows], scope=BotCommandScopeChat(owner),
                                  language_code=LANG)
    except BadRequest as e:
        raise Refused(str(e)) from None
    except TelegramError as e:          # 429 too: left out until the next time
        log.info("the list of the PCs was not written: %s", type(e).__name__)
        return False
    return True


async def read(bot, owner: int) -> list[Entry] | None:
    rows = await raw(bot, owner)
    return None if rows is None else entries(rows)


async def write(bot, owner: int, me: Entry) -> bool:
    """Puts the entry of this PC into the list as it is right now. Nothing while this PC is marked as taken off."""
    if (rows := await raw(bot, owner)) is None:
        return False
    command = f"pc_{me.id}"
    at = next((i for i, r in enumerate(rows) if r["command"] == command), None)
    old = None if at is None else _data(rows[at])
    if old and "gone" in old and old["gone"] > me.since:
        return False
    if at is None and len(entries(rows)) >= MOST:
        log.warning("the list of this bot is full (%d PCs): this one is not added", MOST)
        return False
    mine = {"command": command, "description": describe(me, old if old and "gone" not in old else None)}
    out = [mine if i == at else r for i, r in enumerate(rows) if i == at or not expired(r)]
    return await _put(bot, owner, out if at is not None else [*out, mine])


def strike(name: str) -> None:
    """A PC that was taken off does not come back through the names of `PCS` in the settings."""
    listed = os.environ.get("PCS", "")
    if listed:
        os.environ["PCS"] = ",".join(p for p in listed.split(",") if p.partition("=")[0].strip() != name)
    if books.BOOK:
        struck = {*json.loads(books.BOOK.note("struck") or "[]"), name}
        books.BOOK.note("struck", json.dumps(sorted(struck)))


async def forget(bot, owner: int, id: str) -> bool:  # noqa: A002 - the name of contracts 30.3
    """Puts the mark `gone` in the place of the entry and looks again, because another PC may have written over it. False: not yet; try again."""
    if id.startswith("s-"):             # a name that stands in while Telegram refuses the list: there is no entry to mark
        strike(id[2:])
        return True
    try:
        for _ in range(3):
            if (rows := await raw(bot, owner)) is None:
                return False
            row = next((r for r in rows if r["command"] == f"pc_{id}"), None)
            data = _data(row) if row else None
            if data is None or "gone" in data:
                return True
            strike(data["n"])
            mark = {"command": row["command"], "description": _json({"n": data["n"], "gone": int(telegram_time())})}
            if not await _put(bot, owner, [mark if r is row else r for r in rows]):
                return False
            await asyncio.sleep(LOOK_AGAIN)
    except Refused:
        return False
    return False


def _set_up_at() -> int:
    """When this PC was set up: a new setup is later than the mark that took it off."""
    try:
        at = json.loads(SETUP.read_text())["at"]
        return int(at if isinstance(at, (int, float)) else datetime.fromisoformat(at).timestamp())
    except (OSError, ValueError, KeyError, TypeError):
        return 0


def _common():
    try:
        from vpc.common import pcs as common
        return common.me()
    except Exception:  # noqa: BLE001 - a PC with the bot alone may have no list of its own
        return None


def me(name: str) -> Entry:
    """The entry of this PC. Its id comes from the machine, so a PC that is set up anew takes the place of its own old entry."""
    try:
        machine = MACHINE.read_text().strip()
    except OSError:
        machine = platform.node()
    peer = _common()
    try:
        build = str(json.loads(CHANGES.read_text())[0]["build"])
    except (OSError, ValueError, KeyError, IndexError, TypeError):
        build = ""
    return Entry(hashlib.sha256(f"vpc pc{machine}".encode()).hexdigest()[:8], name, getattr(peer, "host", "") or "",
                 getattr(peer, "system", "") or "linux", _set_up_at(), bool(getattr(peer, "shared", False)),
                 os.environ.get("FACE_GUARD_URL", "unset") != "", build, desktop=any(any(d.glob("*.desktop")) for d in SESSIONS))
