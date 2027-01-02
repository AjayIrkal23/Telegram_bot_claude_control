"""The "/" menu of the bot, and what goes with listening (listener.py): that menu, the list of the PCs, the button that opens the app
(vpc_menu.py) and the questions about files that sent him to another PC."""
from __future__ import annotations

import logging

from telegram.error import TelegramError
from telegram.ext import Application

import files_kept
import ui
import vpc_menu
from pcs import PCS

log = logging.getLogger("claude-rc-bot")
COMMANDS = (("start", "Your PCs"), ("projects", "Projects"), ("sessions", "Running sessions"), ("guard", "Face Guard"))
TAKEN: dict[str, tuple] = {}    # "menu": the commands that Telegram has taken from this PC


def commands() -> tuple:
    """`/guard` only while some PC of the list has Face Guard; `/status` always; `/lock` while some PC has the app."""
    guard = any(e.guard for e in PCS.all)
    listed = tuple(c for c in COMMANDS if c[0] != "guard" or guard)
    status, lock = vpc_menu.COMMANDS
    return (*listed, status, *((lock,) if vpc_menu.installed() or any(e.host for e in PCS.all) else ()))


async def set_commands(app: Application) -> None:
    TAKEN.clear()
    try:
        wanted = commands()
        await app.bot.set_my_commands(wanted)
        TAKEN["menu"] = wanted
    except TelegramError as e:
        log.warning("the command menu was not set yet: %s", e)


async def on_listen(app: Application, started: bool) -> None:
    """`started`: this PC listens from now on. Else a beat has passed: only what Telegram has not taken, or what has changed since, is sent."""
    if started:
        files_kept.moved_back()
    if ui.ALLOWED:
        await PCS.refresh(app.bot, min(ui.ALLOWED), force=started)      # who else is on the bot; at most once a minute
    if started or TAKEN.get("menu") != commands():
        await set_commands(app)
    await vpc_menu.listening(app, started)
