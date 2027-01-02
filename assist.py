"""Where Docketrun Assist, the app of a PC, is reached from the chat (contracts 30.3, ui-chat.md 1)."""
from __future__ import annotations

import asyncio
from collections.abc import Callable
from urllib.parse import quote

import peerway
import pcs
from pcs import PCS, Entry

ASK = 8  # seconds that a PC has for the answer


def here() -> Entry:
    return PCS.me


async def page_of(entry: Entry) -> dict | None:
    """{"host", "up"} of the app of this PC, or of another one over its peer link. None: no app there, or no answer."""
    try:
        if entry.name == PCS.me.name:
            found = await asyncio.wait_for(pcs.call("app_page"), ASK)
        else:
            found = await peerway.page(entry)
    except (RuntimeError, OSError, asyncio.TimeoutError):
        return None
    return found if isinstance(found, dict) else None


async def front(mine: dict | None) -> str | None:
    """The page that the chat opens: the one that lists all PCs while it loads, else this PC's own, else the first of the list that
    loads. `mine`: what `page_of` said of this PC."""
    if home := await peerway.home():
        entry = next((e for e in PCS.all if e.host == home), None)
        theirs = mine if mine and mine.get("host") == home else await page_of(entry) if entry else {"up": True}
        if theirs and theirs.get("up"):
            return home
    if mine and mine.get("up") and mine.get("host"):
        return mine["host"]
    for entry in PCS.all:
        if entry.name != PCS.me.name and entry.host and (theirs := await page_of(entry)) and theirs.get("up"):
            return theirs.get("host") or entry.host
    return None


async def app(entry: Entry) -> Callable[[str], str | None]:
    """view -> the address of that page for `entry`; the function gives None while no page reaches it."""
    mine = await page_of(PCS.me)
    theirs = mine if entry.name == PCS.me.name else await page_of(entry)
    host = (await front(mine) or theirs.get("host")) if theirs and theirs.get("up") else None
    return lambda view: f"https://{host}/tg/?pc={quote(entry.name)}&view={view}" if host else None
