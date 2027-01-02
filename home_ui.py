"""The first page, your PCs, filled in as each one answers, and the page of one PC (ui-chat.md 1 and 2)."""
from __future__ import annotations

import asyncio
from contextlib import suppress

from telegram.error import TelegramError

import assist
import pccall
import peerway
import ui
import views
from panel import SOON, Screen, soon
from pcs import PCS, Entry

ASK = 8  # seconds in which a PC has to answer before it counts as offline


async def _reread(screen: Screen, force: bool = False) -> None:
    """The list may have grown since it was last looked at; a read a minute is enough."""
    with suppress(asyncio.TimeoutError, TelegramError):
        await asyncio.wait_for(PCS.refresh(screen.bot, ui.owner(), force), ASK)    # the list is in the owner's chat, whoever asks


async def _other(entry: Entry, row: dict | None) -> dict | str:
    """What the first page says of another PC. Without a peer link to it only a tap can tell."""
    if row is None:
        return "tap to go there"
    if not row.get("online"):
        return "not reached from here" if entry.host else "tap to go there"
    return peerway.figures(await peerway.card(entry)) or "tap to go there"


def _warnings() -> list[str]:
    """What the list of the PCs says is wrong with one of them."""
    me, names = PCS.me, [e.name for e in PCS.all]
    old = [f"{e.name} still has the old token of this bot. At that PC: sudo vpc {'bot' if e.host else 'setup --change bot'}"
           for e in PCS.all if me.token and e.token and e.token != me.token]
    return old + [f"Two PCs are called {name}. The later one does not answer here: give it another name."
                  for name in sorted({n for n in names if names.count(n) > 1})]


async def home(screen: Screen, at_once: bool = False, note: str = "") -> None:
    """Checks every PC. `at_once` (/start) shows the page before anyone has answered; a tap gives them a moment first."""
    if at_once:
        await soon(screen, _reread(screen), views.home([(e.name, None) for e in PCS.all], note))
    links = {r.get("name"): r for r in await peerway.rows()} if at_once or len(PCS.all) > 1 else {}
    if links.keys() - {e.name for e in PCS.all}:    # a PC has joined since the list was read, and its setup says "Tap /start"
        await _reread(screen, force=True)
    listed, mine = list(PCS.all), PCS.me.name
    guard = next((e.name for e in listed if e.guard), None)
    note = "\n".join(filter(None, (note, *_warnings())))
    answers: dict = {e.name: None for e in listed}

    async def ask(entry: Entry) -> None:
        try:
            own = entry.name == mine
            answers[entry.name] = await (pccall.call(entry, "info", ASK) if own else _other(entry, links.get(entry.name)))
        except Exception as e:  # noqa: BLE001 - Offline or an error of that PC: the page says which
            answers[entry.name] = e

    waiting = {asyncio.ensure_future(ask(e)) for e in listed}
    if not at_once:
        await asyncio.wait(waiting, timeout=SOON)
    while True:
        waiting = {task for task in waiting if not task.done()}
        await screen.show(views.home(list(answers.items()), note, guard), answer=not waiting)
        if not waiting:
            return
        await asyncio.wait(waiting, return_when=asyncio.FIRST_COMPLETED)


async def pc_page(screen: Screen, pc: Entry) -> None:
    job = asyncio.gather(pccall.call(pc, "info", ASK), assist.app(pc))
    info, address = await soon(screen, job, views.waiting(pc.name))
    url = address("home")
    await screen.show(views.pc_page(pc.name, info, guard=pc.name == PCS.me.name and pc.guard,
                                    files=(info.get("vpc") or {}).get("up", False),
                                    app=url.removesuffix("&view=home") if url else None, desktop=pc.desktop))
