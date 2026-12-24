"""The chat side of the Claude login: which account a PC uses, and the switch to another one (`account.py` does it there).

`panel.login` holds a running switch: ["email", pc] waits for the address, ["code", pc, email, state] for the code of the page
(`state` tells this login from one that is begun after it, in the app: `account.outdated`). It is saved, and so is the tmux pane that waits for the code, so a restart of the bot in between loses nothing.
"""
from __future__ import annotations

import logging

import account
import login_views
import views
from panel import Screen, notify, soon
from pcs import Pc
from ui import pc_named

log = logging.getLogger("claude-rc-bot")


async def show(screen: Screen, pc: Pc) -> None:
    who = await soon(screen, pc.call("whoami"), views.waiting(pc.name, login_views.CLAUDE))
    await screen.show(login_views.account(pc.name, who))


async def switch(screen: Screen, pc: Pc) -> None:
    screen.panel.login = ["email", pc.name]
    await screen.show(login_views.email_step(pc.name))


async def typed(screen: Screen, text: str) -> None:
    """What he typed while a login waits for him: the email of the account, then the code of the page."""
    panel = screen.panel
    step = panel.login
    pc = pc_named(step[1])
    if pc is None:  # that PC is gone from the settings
        panel.login = None
    elif step[0] == "email":
        await _email(screen, pc, text)
    else:
        await _code(screen, pc, step[2], step[3] if len(step) > 3 else None, text)  # a step saved before 23 December has no state


async def _email(screen: Screen, pc: Pc, email: str) -> None:
    panel = screen.panel
    if not account.EMAIL_RE.fullmatch(email):
        return await screen.show(login_views.email_step(pc.name, wrong=True))
    await screen.show(login_views.getting_link(pc.name, email))
    started = await pc.call("login", 50, email=email)
    log.info("login %s on %s → %s", email, pc.name, "link" if started["url"] else "no link")
    if not screen.current:  # he went elsewhere while claude was starting, or typed the address again
        return
    if not started["url"]:
        panel.login = None
        return await screen.show(login_views.no_link(pc.name, started["screen"]))
    panel.login, panel.link = ["code", pc.name, email, account.state_of(started["url"])], started["url"]
    panel.save()
    await screen.show(login_views.code_step(pc.name, email, panel.link))


async def _code(screen: Screen, pc: Pc, email: str, seen: str | None, code: str) -> None:
    panel = screen.panel
    if not account.CODE_RE.fullmatch(code):
        return await screen.show(login_views.code_step(pc.name, email, panel.link, wrong=True))
    await screen.show(login_views.checking(pc.name))
    answer = await pc.call("login_code", 50, code=code, seen=seen)
    result = answer["result"]
    log.info("login code on %s → %s", pc.name, result)
    if result != "pending":
        panel.login = None
    shown = "\n".join(line for line in answer["screen"].splitlines() if code not in line)  # not the code again
    if result == "ok":
        page = login_views.logged_in(pc.name, shown, len(answer["running"]), answer["at"])
    else:
        page = login_views.login_stands(pc.name, result, shown)
    if not await screen.show(page) and screen.panel.view != screen.view:
        line = f"✓ {views.bold(pc.name)} is logged in to Claude." if result == "ok" else \
            f"✕ The Claude login on {views.bold(pc.name)} is not done."
        await notify(screen.bot, panel, line)


async def ask_old(screen: Screen, pc: Pc, at: str) -> None:
    await screen.show(login_views.ask_old(pc.name, int(at)))


async def stop_old(screen: Screen, pc: Pc, at: str) -> None:
    """Stops the sessions of the account that was switched away from: those started up to `at`."""
    await screen.show(login_views.stopping_old(pc.name))
    stopped = await pc.call("stop_older", 120, before=int(at))
    log.info("stopped %s sessions of the old account on %s", stopped, pc.name)
    await screen.show(login_views.stopped_old(pc.name, stopped))
