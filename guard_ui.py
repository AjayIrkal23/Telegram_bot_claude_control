"""The chat side of Face Guard, which watches the screen of the PC that this bot runs on (`face_guard.py` talks to its daemon).

The page in the panel and the alerts of the daemon carry the same fg:* buttons; only the panel has a way back.
"""
from __future__ import annotations

import re

from telegram import InlineKeyboardButton as Btn, InlineKeyboardMarkup, Update
from telegram.error import BadRequest
from telegram.ext import ContextTypes

import face_guard
import views
from panel import Screen, panel_for
from pcs import PCS, Pc
from ui import allowed

# fg:<action> -> (POST path or None for a plain refresh, first line of the reply); fg:lock / fg:unlock are also
# the callback_data of the buttons the face-guard daemon puts on its own Telegram alerts
GUARD_ACTIONS = {"lock": ("/api/lock", "✓ Lock sent."), "unlock": ("/api/unlock", "✓ Unlock sent."),
                 "status": (None, "")}


def guard_buttons() -> InlineKeyboardMarkup:
    return InlineKeyboardMarkup([[Btn("Lock", callback_data="fg:lock", api_kwargs={"style": "primary"}),
                                  Btn("Unlock", callback_data="fg:unlock")],
                                 [Btn("↻ Refresh", callback_data="fg:status")]])


async def guard_state(head: str = "") -> tuple[str, InlineKeyboardMarkup]:
    """Fresh status text (under `head`) + buttons. Raises face_guard.Unreachable."""
    text = face_guard.status_text(await face_guard.call("GET", "/api/status"))
    return "\n".join(line for line in (head, text) if line), guard_buttons()


async def show(screen: Screen, pc: Pc) -> None:
    try:
        status = face_guard.status_text(await face_guard.call("GET", "/api/status"))
    except face_guard.Unreachable as e:
        return await screen.show(views.guard_down(pc.name, str(e)))
    await screen.show(views.guard(pc.name, status))


def _panel_pc(message) -> Pc | None:
    """The PC of the Face Guard page in the panel, told by its way back; None for an alert of the daemon."""
    markup = getattr(message, "reply_markup", None)
    datas = [b.callback_data or "" for row in markup.inline_keyboard for b in row] if markup else []
    return next((pc for pc in PCS if f"m:{views.tag(pc.name)}" in datas), None)


async def on_guard_button(update: Update, ctx: ContextTypes.DEFAULT_TYPE) -> None:
    """fg:lock / fg:unlock / fg:status, from the panel or a daemon alert (text or photo)."""
    q = update.callback_query
    if not await allowed(update):
        return
    if learn := re.fullmatch(r"fg:(ok|no):([0-9a-f]{12})", q.data):  # the daemon's "Is this you?" learning photo
        await q.answer()
        return await on_learning_button(q, *learn.groups())
    path, head = GUARD_ACTIONS.get(q.data.partition(":")[2], (None, None))
    if head is None:
        return await q.answer()
    if pc := _panel_pc(q.message):
        return await _on_panel(update, ctx, pc, path, head)
    await q.answer()
    try:
        if path:
            await face_guard.call("POST", path)
        text, kb = await guard_state(head)
    except face_guard.Unreachable as e:
        return await q.message.reply_text(f"Face Guard daemon unreachable: {e}")
    if getattr(q.message, "photo", None):  # a photo alert has no text to edit: send a fresh status instead
        return await q.message.reply_html(text, reply_markup=kb)
    try:
        await q.edit_message_text(text, parse_mode="HTML", reply_markup=kb)
    except BadRequest as e:  # Refresh with nothing new to show
        if "not modified" not in str(e).lower():
            raise


async def _on_panel(update: Update, ctx: ContextTypes.DEFAULT_TYPE, pc: Pc, path: str | None, head: str) -> None:
    q = update.callback_query
    panel = panel_for(ctx, q.message.chat.id)
    panel.message = q.message.message_id
    screen = Screen(ctx.bot, panel, f"gd:{views.tag(pc.name)}", q)
    try:
        if path:
            await face_guard.call("POST", path)
        status = face_guard.status_text(await face_guard.call("GET", "/api/status"))
        await screen.show(views.guard(pc.name, status, head))
    except face_guard.Unreachable as e:
        await screen.show(views.guard_down(pc.name, str(e)))
    finally:
        await screen.toast()
        panel.save()


async def on_learning_button(q, verdict: str, item: str) -> None:
    """fg:ok:<id> approves the proposed view; fg:no:<id> forgets it (the daemon blocklists it)."""
    try:
        if verdict == "ok":
            await face_guard.call("POST", f"/api/learning/items/{item}/approve")
        else:
            await face_guard.call("DELETE", f"/api/learning/items/{item}")
    except face_guard.Unreachable as e:
        return await q.message.reply_text(f"⚠️ Face Guard: {e}")
    try:
        await q.edit_message_reply_markup(reply_markup=None)  # answered: no second tap
    except BadRequest:
        pass
    await q.message.reply_text("✅ Learned. Face Guard will know you at this angle." if verdict == "ok" else
                               "❌ Forgotten. Face Guard will not learn this face again.")
