"""What every part of the chat needs: who may use the bot, and which PC a button or a remembered name means."""
from __future__ import annotations

import logging
import os

from telegram import Update

from pcs import PCS, Pc
from views import tag

log = logging.getLogger("claude-rc-bot")
ALLOWED = {int(x) for x in os.environ.get("ALLOWED_USER_IDS", "").replace(" ", "").split(",") if x}
DENY_TEXT = os.environ.get("DENY_TEXT", "Not allowed.")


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


def pc_named(name: str | None) -> Pc | None:
    return next((pc for pc in PCS if pc.name == name), None)


def pc_tagged(mark: str) -> Pc | None:
    """The PC that the data of a button names; None when it names none (a button from an older version of the bot)."""
    return next((pc for pc in PCS if tag(pc.name) == mark), None)
