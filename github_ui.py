"""The chat side of GitHub: who a PC is logged in as, and a new login by one-time code (`github.py` does the work on that PC)."""
from __future__ import annotations

import asyncio
import logging
import time

import login_views
import views
from panel import Screen, background, notify, soon
from pcs import Offline, Pc

log = logging.getLogger("claude-rc-bot")
VALID = 15 * 60  # seconds that GitHub accepts a code


async def show(screen: Screen, pc: Pc) -> None:
    user = await soon(screen, pc.call("github", 15), views.waiting(pc.name, login_views.GITHUB))
    await screen.show(login_views.github(pc.name, user))


async def login(screen: Screen, pc: Pc) -> None:
    await screen.show(login_views.github_asking(pc.name))
    started = await pc.call("github_login", 50)
    log.info("github login on %s → %s", pc.name, "code" if started["code"] else "no code")
    if not started["code"]:
        return await screen.show(login_views.github_no_code(pc.name, started["screen"]))
    if await screen.show(login_views.github_code(pc.name, started["code"], time.time() + VALID)):  # else he never saw it
        background(report(screen, pc, started["code"]))  # not awaited: a restart of the bot does not wait for him


async def report(screen: Screen, pc: Pc, code: str) -> None:
    """Waits until he has entered the code, then says how it ended: in the panel, or beside it if he has moved on."""
    end, answer = time.monotonic() + VALID, {"state": "pending"}
    while answer["state"] == "pending" and time.monotonic() < end:
        try:
            answer = await pc.call("github_result", 45, code=code)
        except Offline:
            await asyncio.sleep(5)
    state, user = answer["state"], answer.get("user")
    log.info("github login on %s → %s", pc.name, state)
    page = login_views.github_done(pc.name, state, user, answer.get("screen", ""))
    if not await screen.show(page) and state != "gone" and screen.panel.view != screen.view:
        await notify(screen.bot, screen.panel, login_views.github_note(pc.name, state, user))
