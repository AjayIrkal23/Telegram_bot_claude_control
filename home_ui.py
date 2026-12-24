"""The first page, which PC, filled in as each one answers, and the page of one PC."""
from __future__ import annotations

import asyncio

import assist
import face_guard
import views
from panel import SOON, Screen, soon
from pcs import PCS, Pc

ASK = 8  # seconds in which a PC has to answer before it counts as offline


async def home(screen: Screen, at_once: bool = False, note: str = "") -> None:
    """Checks every PC. `at_once` (/start) shows the page before anyone has answered; a tap gives them a moment first."""
    answers: dict = {pc.name: None for pc in PCS}

    async def ask(pc: Pc) -> None:
        try:
            answers[pc.name] = await pc.call("info", ASK)
        except Exception as e:  # noqa: BLE001 - Offline or an error of that PC: the page says which
            answers[pc.name] = e

    waiting = {asyncio.ensure_future(ask(pc)) for pc in PCS}
    if not at_once:
        await asyncio.wait(waiting, timeout=SOON)
    while True:
        waiting = {task for task in waiting if not task.done()}
        await screen.show(views.home(list(answers.items()), note), answer=not waiting)
        if not waiting:
            return
        await asyncio.wait(waiting, return_when=asyncio.FIRST_COMPLETED)


async def pc_page(screen: Screen, pc: Pc) -> None:
    info, app = await soon(screen, asyncio.gather(pc.call("info", ASK), assist.pages(pc)), views.waiting(pc.name))
    await screen.show(views.pc_page(pc.name, info, guard=pc.here and bool(face_guard.URL), files=(app[pc.name] or {}).get("up", False)))
