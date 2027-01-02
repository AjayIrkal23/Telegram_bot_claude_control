"""Lock everything (contracts 26.6): this PC first, then every one with the app that the list or the peer link names. It only takes
access away, so it asks nobody and waits for no PC longer than a few seconds."""
from __future__ import annotations

import asyncio
import re
from types import SimpleNamespace

import peerway
import vpc_menu
from pcs import PCS, call

ASK = 8
MOST = 20           # names in each list of an answer, as many as PCs on a bot (26.5, 26.7)


async def _own() -> str | None:
    """Locks this PC. None: it is locked, or has no app; else why it is not."""
    if not vpc_menu.installed():
        return ""
    try:
        await asyncio.wait_for(call("vpc", cmd="lock_all", args={}), ASK)
    except asyncio.TimeoutError:
        return f"{PCS.me.name} did not answer in time."
    except Exception as e:  # noqa: BLE001 - whatever failed, it is said
        return str(e) or type(e).__name__
    return None


def _names(found) -> list[str]:
    """The names of PCs in an answer. Not that of this PC, which knows itself whether it is locked."""
    found = found if isinstance(found, list) else []
    return [n for n in found if isinstance(n, str) and re.fullmatch("[a-z][a-z0-9-]{0,19}", n) and n != PCS.me.name][:MOST]


def _believed(name: str, answer: dict, passes_on: bool) -> tuple[list[str], list[str]]:
    """(locked, not confirmed) after the answer of the PC `name`. A PC speaks for itself alone; only the one whose page lists all passes the lock
    on, and its word about the others counts (27.4)."""
    locked, missed = _names(answer.get("locked")), _names(answer.get("missed"))
    itself = name in locked or bool(locked and not missed)      # with nothing missed it is locked, also when it has a newer name than is known here
    if passes_on:
        return locked, missed if itself else [name, *missed]
    others = [n for n in (*locked, *missed) if n != name]
    if name not in (*locked, *missed):
        others = others[1:]             # the first one is that newer name of its own
    return [name] if itself else [], others if itself else [name, *others]


async def lock_all(bot) -> tuple[list[str], list[str], list[str], list[str], list[str]]:
    """(locked, answered but not confirmed, not reached from here, those of another bot, why this PC is not locked). In each list those that this
    PC knows itself come before the names that only another one gave: a page shows the first ones."""
    own = asyncio.ensure_future(_own())            # before the others: a slow link must not keep this one open
    rows = {r.get("name"): r for r in await peerway.rows()}
    others = {e.name: e for e in PCS.all if e.name != PCS.me.name and e.host}
    for name, row in rows.items():                  # a peer that the list does not name, such as one with another bot
        if row.get("host"):                         # without an address it has no app, and is named in neither group
            others.setdefault(name, SimpleNamespace(name=name, host=row["host"]))
    others.pop(PCS.me.name, None)
    mine = getattr(bot, "id", None)

    async def one(name: str, entry) -> tuple[list, list, list, list]:
        row = rows.get(name)
        if row and row.get("host") != entry.host:       # another PC that calls itself so: what the app knows of it says nothing of this one
            row = None
        if row and row.get("online") and (answer := await peerway.lock_all(entry)):
            return *_believed(name, answer, row.get("page") == "theirs"), [], []
        if row and row.get("bot_id") and mine and row["bot_id"] != mine:
            return [], [], [], [name]
        return [], [], [name], []

    results = await asyncio.gather(*(one(name, entry) for name, entry in others.items()))
    why = await own
    locked, unsure, away, foreign = (sorted((n for groups in results for n in groups[i]), key=lambda n: n not in others) for i in range(4))
    done = ([PCS.me.name] if why is None else []) + locked
    missed = [n for n in away if n not in done]
    unsure = [n for n in unsure if n not in (*done, *missed)]       # one that another PC names and that was not reached here is not reached
    return list(dict.fromkeys(done)), list(dict.fromkeys(unsure)), missed, foreign, [why] if why else []
