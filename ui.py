"""What every part of the chat needs: who may use the bot, and which PC a button or a remembered name means."""
from __future__ import annotations

import logging
import os

from telegram import Update

from pcs import PCS, Entry
from views import tag  # noqa: F401 - the pages take it from here

log = logging.getLogger("claude-rc-bot")
ALLOWED: set[int] = set()
DENY_TEXT = "Not allowed."


def read() -> None:
    """The settings of the chat from the environment: at the start, and again after a reload."""
    global DENY_TEXT
    ALLOWED.clear()
    ALLOWED.update(int(x) for x in os.environ.get("ALLOWED_USER_IDS", "").replace(" ", "").split(",") if x)
    DENY_TEXT = os.environ.get("DENY_TEXT", "Not allowed.")


read()


def owner() -> int:
    """The first of ALLOWED_USER_IDS, in whose chat the list of PCs is kept. Asked each time, because a reload may change it."""
    return min(ALLOWED, default=0)


async def allowed(update: Update) -> bool:
    """True for ALLOWED users; anyone else is logged and gets DENY_TEXT (nothing else happens)."""
    u = update.effective_user
    if u and u.id in ALLOWED:
        return True
    log.warning("denied user id=%s username=%s", u and u.id, u and u.username)
    if update.callback_query:
        await update.callback_query.answer(DENY_TEXT, show_alert=True)
    elif update.effective_message:
        await update.effective_message.reply_text(DENY_TEXT)
    return False


def pc_named(name: str | None) -> Entry | None:
    return PCS.named(name) if name else None


def pc_tagged(mark: str) -> Entry | None:
    """The PC that the data of a button names; None when it names none (a PC that was taken off the list)."""
    return PCS.tagged(mark)
