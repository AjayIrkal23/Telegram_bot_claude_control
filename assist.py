"""Where Docketrun Assist, the app of a PC, is reached from the chat."""
from __future__ import annotations

import asyncio
from collections.abc import Callable
from urllib.parse import quote

from pcs import PCS, Pc

ASK = 8  # seconds that a PC has for the answer


def here() -> Pc:
    return next(pc for pc in PCS if pc.here)


async def pages(*pcs: Pc) -> dict[str, dict | None]:
    """name -> {"host", "up"} of these PCs; None for one that is off, or has no app."""
    found = await asyncio.gather(*(pc.call("vpc", ASK, cmd="page") for pc in pcs), return_exceptions=True)
    return {pc.name: answer if isinstance(answer, dict) else None for pc, answer in zip(pcs, found)}


def address(found: dict[str, dict | None], pc: str) -> Callable[[str], str | None]:
    """view -> address of that page for `pc`, None when the app does not reach it. The page of the PC that listens serves all; while it does not
    load, each PC has its own."""
    there, mine = found.get(pc), found.get(here().name)
    page = next((p for p in (mine, there) if p and p["up"]), None) if there and there["up"] else None
    return lambda view: f"https://{page['host']}/tg/?pc={quote(pc)}&view={view}" if page else None


async def app(pc: Pc) -> Callable[[str], str | None]:
    return address(await pages(*{pc, here()}), pc.name)
