"""The chat side of Face Guard, which watches the screen of the PC that this bot runs on (`face_guard.py` talks to its daemon).

The page in the panel and the alerts of the daemon carry the same fg:* buttons; only the panel has a way back.
"""
from __future__ import annotations

import html
import re

from telegram import InaccessibleMessage, InlineKeyboardButton as Btn, InlineKeyboardMarkup, Update
from telegram.error import BadRequest
from telegram.ext import ContextTypes

import assist
import face_guard
import views
from panel import Screen, panel_for
from pcs import PCS, Entry
from ui import allowed

# fg:<action> -> (POST path or None for a plain refresh, first line of the reply); fg:lock / fg:unlock are also
# the callback_data of the buttons the face-guard daemon puts on its own Telegram alerts
GUARD_ACTIONS = {"lock": ("/api/lock", "✓ Lock sent."), "unlock": ("/api/unlock", "✓ Unlock sent."),
                 "status": (None, "")}


def guard_buttons() -> InlineKeyboardMarkup:
    return InlineKeyboardMarkup([[Btn("Lock", callback_data="fg:lock", api_kwargs={"style": "primary"}),
                                  Btn("Unlock", callback_data="fg:unlock")],
                                 [Btn("↻ Refresh", callback_data="fg:status")]])


async def _state(path: str | None) -> str:
    """The state after the action `path`, as HTML. Raises face_guard.Unreachable, but not for the state alone once the action
    went through: "does not answer" would hide that the screen is locked, or open, now."""
    if path:
        await face_guard.call("POST", path)
    try:
        return face_guard.status_text(await face_guard.call("GET", "/api/status"))
    except face_guard.Unreachable as e:
        if not path:
            raise
        return f"○ Its state could not be read: {html.escape(str(e))}"


async def _page(pc: Entry, path: str | None = None, head: str = "") -> tuple[str, list]:
    """The page of `pc`, after the action `path`. Face Guard answers only on its own PC: a page about another PC stays in the chat when
    the chat moves here, and its buttons must not lock or unlock the screen here."""
    if pc.name != assist.here().name:
        return views.guard_down(pc.name, f"only {pc.name} itself can ask it, and the chat is on {assist.here().name} now")
    if not pc.guard:                                    # the list says which PC has it
        text = f"{views.title(pc.name, 'Face Guard')}\n○ Face Guard is not set up on this PC."
        return text, [views.back(pc.name, f"m:{views.tag(pc.name)}")]
    try:
        return views.guard(pc.name, await _state(path), head)
    except face_guard.Unreachable as e:
        return views.guard_down(pc.name, str(e))


async def show(screen: Screen, pc: Entry) -> None:
    await screen.show(await _page(pc))


def _panel_pc(message) -> Entry | None:
    """The PC of the Face Guard page in the panel, told by its way back; None for an alert of the daemon."""
    markup = getattr(message, "reply_markup", None)
    datas = [b.callback_data or "" for row in markup.inline_keyboard for b in row] if markup else []
    return next((pc for pc in PCS.all if f"m:{views.tag(pc.name)}" in datas), None)


async def on_guard_button(update: Update, ctx: ContextTypes.DEFAULT_TYPE) -> None:
    """fg:lock / fg:unlock / fg:status, from the panel or a daemon alert (text or photo)."""
    q = update.callback_query
    if not await allowed(update):
        return
    if learn := re.fullmatch(r"fg:(ok|no):([0-9a-f]{12})", q.data):  # the daemon's "Is this you?" learning photo
        await q.answer()
        return await on_learning_button(ctx.bot, q, *learn.groups())
    path, head = GUARD_ACTIONS.get(q.data.partition(":")[2], (None, None))
    if head is None:
        return await q.answer()
    if pc := _panel_pc(q.message):
        return await _on_panel(update, ctx, pc, path, head)
    await q.answer()
    try:
        text = "\n".join(line for line in (head, await _state(path)) if line)
    except face_guard.Unreachable as e:
        return await ctx.bot.send_message(q.message.chat.id, f"✕ Face Guard does not answer: {e}")
    if _editable(q.message) and not getattr(q.message, "photo", None):  # a photo alert has no text to edit
        try:
            return await q.edit_message_text(text, parse_mode="HTML", reply_markup=guard_buttons())
        except BadRequest as e:
            if "not modified" in str(e).lower():  # Refresh with nothing new to show
                return
    await ctx.bot.send_message(q.message.chat.id, text, parse_mode="HTML", reply_markup=guard_buttons())


def _editable(message) -> bool:
    """Of a message that is older than 48 hours Telegram hands out only the number."""
    return not isinstance(message, InaccessibleMessage)


async def _on_panel(update: Update, ctx: ContextTypes.DEFAULT_TYPE, pc: Entry, path: str | None, head: str) -> None:
    q = update.callback_query
    panel = panel_for(ctx, q.message.chat.id)
    panel.message = q.message.message_id
    screen = Screen(ctx.bot, panel, f"gd:{views.tag(pc.name)}", q)
    try:
        await screen.show(await _page(pc, path, head))
    finally:
        await screen.toast()
        panel.save()


async def on_learning_button(bot, q, verdict: str, item: str) -> None:
    """fg:ok:<id> approves the proposed view; fg:no:<id> forgets it (the daemon blocklists it)."""
    chat = q.message.chat.id
    try:
        if verdict == "ok":
            await face_guard.call("POST", f"/api/learning/items/{item}/approve")
        else:
            await face_guard.call("DELETE", f"/api/learning/items/{item}")
    except face_guard.Unreachable as e:
        return await bot.send_message(chat, f"✕ Face Guard: {e}")
    if _editable(q.message):
        try:
            await q.edit_message_reply_markup(reply_markup=None)  # answered: no second tap
        except BadRequest:
            pass
    await bot.send_message(chat, "✓ Learned. Face Guard will know you at this angle." if verdict == "ok" else
                           "✕ Forgotten. Face Guard will not learn this face again.")
