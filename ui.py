"""What every part of the chat needs: who may use the bot, which PC was chosen, its menu, and the values behind buttons."""
from __future__ import annotations

import itertools
import logging
import os
import time

from telegram import InlineKeyboardButton as Btn, KeyboardButton, ReplyKeyboardMarkup, Update
from telegram.ext import ContextTypes

import face_guard
from pcs import PCS, Pc

log = logging.getLogger("claude-rc-bot")
ALLOWED = {int(x) for x in os.environ.get("ALLOWED_USER_IDS", "").replace(" ", "").split(",") if x}
DENY_TEXT = os.environ.get("DENY_TEXT", "Not allowed.")
LIST, HOME, RUNNING, GUARD = "📂 Projects", "🏠 Claude at ~", "🟢 Sessions", "🛡 Face Guard"
ACCOUNT, GITHUB, SWITCH = "🔑 Account", "🐙 GitHub", "🔁 Switch PC"
MENU_TEXTS = (LIST, HOME, RUNNING, GUARD, ACCOUNT, GITHUB, SWITCH)
KEEP_LISTS = 30                      # lists/folders/chat lists remembered per chat (older buttons say "out of date")
# not from 1: after a restart a button of an old message would hit a new list with the same number, maybe on the other PC
LIST_IDS = itertools.count(int(time.time()))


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


def chosen(ctx: ContextTypes.DEFAULT_TYPE) -> Pc | None:
    """The PC of the last tapped card; None before one was tapped (also after a restart of the bot)."""
    index = ctx.chat_data.get("pc")
    return PCS[index] if index is not None else None


def pc_at(index: str) -> Pc:
    """The PC of a button. Buttons from before there were two PCs carry no number: they belong to the first."""
    return PCS[int(index or 0)]


def menu(pc: Pc) -> ReplyKeyboardMarkup:
    """The keyboard for `pc`. Its name stays readable in the text field. Face Guard watches the screen of one PC only."""
    rows = [(LIST, HOME, RUNNING), (ACCOUNT, GITHUB, SWITCH), *([(GUARD,)] if pc.here and face_guard.URL else [])]
    return ReplyKeyboardMarkup([[KeyboardButton(t) for t in row] for row in rows],
                               resize_keyboard=True, input_field_placeholder=f"{pc.name}: tap, or type a project name")


def remember(ctx: ContextTypes.DEFAULT_TYPE, kind: str, value) -> str:
    """Id of `value` in this chat's snapshots of `kind` (last KEEP_LISTS kept): buttons carry the id,
    since paths and chat lists don't fit in 64 bytes of callback data."""
    store = ctx.chat_data.setdefault(kind, {})
    key = str(next(LIST_IDS))
    store[key] = value
    for old in list(store)[:-KEEP_LISTS]:
        del store[old]
    return key


def recall(ctx: ContextTypes.DEFAULT_TYPE, kind: str, key: str):
    return ctx.chat_data.get(kind, {}).get(key)


def nav_row(prefix: str, n: int, pages: int) -> list[Btn]:
    nav = [Btn("◀", callback_data=f"{prefix}:{n - 1}")] if n > 0 else []
    nav += [Btn(f"{min(n, pages - 1) + 1}/{pages}", callback_data="noop")]
    return nav + ([Btn("▶", callback_data=f"{prefix}:{n + 1}")] if n < pages - 1 else [])
