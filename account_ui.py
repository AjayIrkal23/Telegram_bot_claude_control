"""The chat side of the Claude login: which account a PC uses, and the switch to another one (`account.py` does it there).

`panel.login` holds a running switch: ["email", pc] waits for the address, ["code", pc, email, state] for the code of the page
(`state` tells this login from one that is begun after it, in the app: `account.outdated`). It is saved, and so is the tmux pane that waits for the code, so a restart of the bot in between loses nothing.
"""
from __future__ import annotations

import asyncio
import logging
from contextlib import suppress

from telegram.error import TelegramError

import account
import login_views
import pccall
import views
from home_ui import home
from marks import MARKS
from panel import Screen, finish, soon
from pcs import Entry
from tasks import once
from ui import pc_named

log = logging.getLogger("claude-rc-bot")
CHECKING: dict[tuple[str, str], asyncio.Future] = {}  # (PC, code) on its way: the same one sent again waits for that answer
ASKING: dict[tuple[str, str], asyncio.Future] = {}    # (PC, email) whose link is on its way: the same
STOPPING: dict[str, asyncio.Future] = {}              # PC -> the stop of the old account's sessions that runs


async def show(screen: Screen, pc: Entry) -> None:
    who = await soon(screen, pccall.call(pc, "whoami"), views.waiting(pc.name, login_views.CLAUDE))
    await screen.show(login_views.account(pc.name, who))


async def switch(screen: Screen, pc: Entry) -> None:
    screen.panel.login = ["email", pc.name]
    await screen.show(login_views.email_step(pc.name))


async def typed(screen: Screen, text: str) -> None:
    """What he typed while a login waits for him: the email of the account, then the code of the page."""
    panel = screen.panel
    step = panel.login
    pc = pc_named(step[1])
    if pc is None:  # that PC is gone from the settings
        panel.login = None
        await home(screen, note="That PC is not on your list any more.")
    elif step[0] == "email":
        await _email(screen, pc, text)
    else:
        await _code(screen, pc, step, text)


async def _email(screen: Screen, pc: Entry, email: str) -> None:
    panel = screen.panel
    if not account.EMAIL_RE.fullmatch(email):
        return await screen.show(login_views.email_step(pc.name, wrong=True))
    await screen.show(login_views.getting_link(pc.name, email))
    call, _ = once(ASKING, (pc.name, email), lambda: pccall.call(pc, "login", 50, email=email))     # sent twice: one login
    started = await asyncio.shield(call)
    log.info("login %s on %s → %s", email, pc.name, "link" if started["url"] else "no link")
    if not screen.current:  # he went elsewhere while claude was starting, or typed the address again
        return
    if not started["url"]:
        panel.login = None
        return await screen.show(login_views.no_link(pc.name, started["screen"]))
    panel.login, panel.link = ["code", pc.name, email, account.state_of(started["url"])], started["url"]
    panel.save()
    await screen.show(login_views.code_step(pc.name, email, panel.link))


async def _code(screen: Screen, pc: Entry, step: list, code: str) -> None:
    panel = screen.panel
    if not account.CODE_RE.fullmatch(code):
        code = next((sent for name, sent in CHECKING if name == pc.name), "")
        if not code:  # else a word typed meanwhile, which must not cover how the code ends
            return await screen.show(login_views.code_step(pc.name, step[2], panel.link, wrong=True))
    with suppress(TelegramError):  # his message with the code is gone already: a picture of the progress is not worth losing it
        await screen.show(login_views.checking(pc.name))
    what = pc.name, code
    if what not in CHECKING:  # typed twice, the second would hear "this login is over" after the first has logged in
        seen = step[3] if len(step) > 3 else None  # a step saved before 23 December has no state
        CHECKING[what] = asyncio.ensure_future(pccall.call(pc, "login_code", 50, code=code, seen=seen))
        CHECKING[what].add_done_callback(lambda _: CHECKING.pop(what, None))
    try:
        answer = await CHECKING[what]
        who = await pccall.call(pc, "whoami") if answer["result"] == "gone" else ""
    except Exception as e:  # noqa: BLE001 - whatever failed, he has to hear it, wherever he is
        log.warning("login code on %s failed: %r", pc.name, e)
        return await _tell(screen, views.trouble(pc.name, e, screen.view), login_views.unknown_note(pc.name, str(e) or type(e).__name__))
    result = answer["result"]
    log.info("login code on %s → %s", pc.name, result)
    if result != "pending" and panel.login is step:  # he may have begun another one meanwhile
        panel.login = None
    shown = account.without(answer["screen"], code)
    if result == "ok":
        page = login_views.logged_in(pc.name, shown, len(answer["running"]), answer["at"])
    elif who.partition(" (")[0].casefold() == step[2].casefold():  # over because it worked: claude was called busy, and then finished
        page, result = login_views.account(pc.name, who), "ok"
    else:
        page = login_views.login_stands(pc.name, result, shown)
    await _tell(screen, page, login_views.claude_note(pc.name, result))


async def _tell(screen: Screen, page: tuple, note: str, bad: bool = True, life: float = 0, first: bool = True) -> None:
    """How it ended, on the page or beside it when he has moved on, and again while Telegram does not take it. Of the same tap twice
    only one says it beside."""
    if screen.current or (first and screen.panel.view != screen.view):
        await finish(screen, page, bad, (note, ()), life, wait=False)


async def ask_old(screen: Screen, pc: Entry, at: str) -> None:
    await screen.show(login_views.ask_old(pc.name, int(at), MARKS.new("so", views.tag(pc.name), at)))


async def stop_old(screen: Screen, pc: Entry, at: str, spent: str) -> None:
    """Stops the sessions of the account that was switched away from: those started up to `at`."""
    state = MARKS.take(spent, "so", views.tag(pc.name), at)
    if state == "used" and pc.name not in STOPPING:
        return await screen.toast("Done already.")          # a second tap: the page stays as it is
    if state == "unknown":                                  # over 60 s old, or from before a start of the bot
        await screen.toast("That question is old. Here it is again.")
        return await ask_old(screen, pc, at)
    call, first = once(STOPPING, pc.name, lambda: pccall.call(pc, "stop_older", 120, before=int(at)))
    if not first:
        await screen.toast("Already stopping them.")
    with suppress(TelegramError):
        await screen.show(login_views.stopping_old(pc.name))
    try:
        stopped = await asyncio.shield(call)
    except Exception as e:  # noqa: BLE001 - he may be on another page by now
        log.error("stopping the sessions of the old account on %s failed: %r", pc.name, e, exc_info=e)
        return await _tell(screen, views.trouble(pc.name, e, screen.view), login_views.not_stopped_note(pc.name), first=first)
    if first:
        log.info("stopped %s sessions of the old account on %s", stopped, pc.name)
    await _tell(screen, login_views.stopped_old(pc.name, stopped), login_views.stopped_note(pc.name, stopped), bad=False, life=30, first=first)
