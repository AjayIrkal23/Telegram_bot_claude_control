"""Telegram bot: pick a PC, list its projects, tap one -> new Claude Code Remote Control session there,
or resume one of its past chats (picked by title) with Remote Control on.

Env (see .env.example): TELEGRAM_BOT_TOKEN, ALLOWED_USER_IDS, DENY_TEXT, PC_NAME, PCS, PROJECTS_ROOT, CLAUDE_CMD,
FACE_GUARD_URL (the face-guard daemon behind the 🛡 Face Guard button, /guard and the daemon's fg:* alert buttons).
Only ALLOWED_USER_IDS may use it; anyone else gets DENY_TEXT and their id is logged (that is how
you find your own id the first time).
"""
from __future__ import annotations

import asyncio
import html
import logging
import os
import time
from collections import defaultdict
from pathlib import Path

from telegram import InlineKeyboardButton as Btn, InlineKeyboardMarkup, ReplyKeyboardRemove, Update
from telegram.ext import Application, CallbackQueryHandler, CommandHandler, ContextTypes, MessageHandler, filters

import lead
from account_ui import login_step, on_account_button, show_account
from agent import URL_WAIT
from github_ui import on_github_button, show_github
from guard_ui import cmd_guard, on_guard_button, show_guard
from pcs import PCS, Offline, Pc
from ui import (ACCOUNT, ALLOWED, GITHUB, GUARD, HOME, LIST, MENU_TEXTS, RUNNING, SWITCH, allowed, chosen, log, menu, pc_at,
                recall, remember)
from views import bold, card, chats_markup, projects_markup, session_buttons

OPENING: defaultdict[str, asyncio.Lock] = defaultdict(asyncio.Lock)  # one open at a time per folder (double taps)


async def show_pcs(update: Update, ctx: ContextTypes.DEFAULT_TYPE) -> None:
    """Pings every PC and shows one card for each that answers. Nothing is chosen until a card is tapped."""
    ctx.chat_data.pop("pc", None)
    msg = update.effective_message
    await msg.reply_chat_action("typing")
    answers = await asyncio.gather(*(pc.call("info", 8) for pc in PCS), return_exceptions=True)
    online = [(pc, a) for pc, a in zip(PCS, answers) if isinstance(a, dict)]
    broken = [f"\n⚠️ {pc.name}: {a}" for pc, a in zip(PCS, answers) if not isinstance(a, (dict, Offline))]
    await msg.reply_text(f"Which PC do you want to control? {len(online)} of {len(PCS)} online.{''.join(broken)}",
                         reply_markup=ReplyKeyboardRemove())
    for pc, info in online:
        text, kb = card(pc, info)
        await msg.reply_html(text, reply_markup=kb)


async def cmd_start(update: Update, ctx: ContextTypes.DEFAULT_TYPE) -> None:
    if await allowed(update):
        ctx.chat_data.pop("login", None)
        await show_pcs(update, ctx)


async def on_text(update: Update, ctx: ContextTypes.DEFAULT_TYPE) -> None:
    if not await allowed(update):
        return
    text = update.effective_message.text.strip()
    if text in MENU_TEXTS:
        ctx.chat_data.pop("login", None)  # a menu tap abandons a half-done account switch
    elif step := ctx.chat_data.get("login"):
        return await login_step(update, ctx, step, text)
    if text == GUARD:
        return await show_guard(update)
    pc = chosen(ctx)
    if pc is None or text == SWITCH:
        return await show_pcs(update, ctx)
    if text == RUNNING:
        return await show_sessions(update, pc)
    if text == ACCOUNT:
        return await show_account(update, pc)
    if text == GITHUB:
        return await show_github(update, pc)
    if text == HOME:  # like the desktop terminal icon: Claude in ~
        return await choose(update, ctx, pc, await pc.call("folder"))
    listing = await pc.call("projects")
    if text != LIST:  # search
        listing["names"] = [n for n in listing["names"] if text.lower() in n.lower()]
        if not listing["names"]:
            return await update.effective_message.reply_text(f"No project on {pc.name} matches “{text}”.")
    msg, kb = projects_markup(pc, listing, 0, ctx)
    await update.effective_message.reply_html(msg, reply_markup=kb)


async def show_sessions(update: Update, pc: Pc) -> None:
    running = await pc.call("running")
    if not running:
        return await update.effective_message.reply_text(f"No Claude sessions running on {pc.name}.")
    for s in running:
        await update.effective_message.reply_html(
            f"{bold(Path(s['folder']).name)} on {bold(pc.name)} — {'💀 exited' if s['dead'] else '🟢 running'}",
            reply_markup=session_buttons(pc, s["name"]))


async def choose(update: Update, ctx: ContextTypes.DEFAULT_TYPE, pc: Pc, folder: dict) -> None:
    """A tapped folder: already running → say so (one session per folder); else ask new chat or resume."""
    path = folder["path"]
    if folder["running"]:
        return await open_project(update, pc, path)
    fid = remember(ctx, "folders", (pc, path))
    await update.effective_message.reply_html(
        f"{bold(Path(path).name)} on {bold(pc.name)} — start a new Claude session or resume a past chat?",
        reply_markup=InlineKeyboardMarkup([[Btn("🆕 New session", callback_data=f"n:{fid}"),
                                            Btn("⏪ Resume", callback_data=f"r:{fid}")]]))


async def open_project(update: Update, pc: Pc, path: str, chat: dict | None = None) -> None:
    what = f"Resuming “{html.escape(chat['title'][:60])}” in" if chat else "Starting Claude in"
    msg = await update.effective_message.reply_html(f"{what} {bold(Path(path).name)} on {bold(pc.name)}…")
    async with OPENING[f"{pc.name}:{path}"]:  # a 2nd tap waits for the 1st, then finds the session running
        await start_and_report(msg, pc, path, chat)


async def start_and_report(msg, pc: Pc, path: str, chat: dict | None = None) -> None:
    name, t0 = Path(path).name, time.monotonic()
    try:
        r = await pc.call("open_chat", 90, path=path, chat=chat and chat["id"])
    except Exception as e:  # tmux/claude missing, ~/.claude.json unwritable, the PC went offline etc.
        log.warning("start %s on %s failed: %r", path, pc.name, e)
        return await msg.edit_text(f"❌ Could not start: {e}")
    url, tail = r["url"], r["tail"]
    log.info("%s %s on %s → %s in %.1fs%s", "resume" if chat else "new", path, pc.name,
             url or ("no link" if r["state"] == "running" else r["state"]), time.monotonic() - t0,
             f"; pane: {tail[-500:]!r}" if tail else "")
    if r["state"] == "stopped":
        return await msg.edit_text(f"⏹ The session for {name} was stopped while starting.")
    if not url and r["state"] == "exited":
        return await msg.edit_text(f"❌ Claude exited in {bold(name)} on {bold(pc.name)}:\n"
                                   f"<pre>{html.escape(tail[-3500:])}</pre>", parse_mode="HTML")
    if r["reused"]:  # one session per folder
        head = "Already running" + (" — not resumed; Stop it, then resume" if chat else "")
    else:
        head = f"✅ Resumed “{html.escape(chat['title'][:60])}”" if chat else "✅ Started"
    body = (f'\n<a href="{html.escape(url)}">Open in Claude</a> — {"the chat" if chat else "a chat session"} is ready.'
            if url else
            f"\nNo link after {URL_WAIT}s — in the Claude app open Code → {html.escape(name)}. "
            f"Its screen:\n<pre>{html.escape(tail[-3000:])}</pre>")
    await msg.edit_text(f"{head}: {bold(name)} on {bold(pc.name)}{body}", parse_mode="HTML",
                        reply_markup=session_buttons(pc, r["session"]), disable_web_page_preview=True)


async def on_button(update: Update, ctx: ContextTypes.DEFAULT_TYPE) -> None:
    q = update.callback_query
    if not await allowed(update):
        return
    await q.answer()
    kind, _, arg = q.data.partition(":")
    if kind == "pc":
        pc = pc_at(arg)
        ctx.chat_data["pc"] = pc.index
        await q.message.reply_html(f"🖥 You control {bold(pc.name)} now.", reply_markup=menu(pc))
    elif kind in ("p", "o"):
        await on_project_button(update, ctx, kind, arg)
    elif kind in ("n", "r"):
        await on_folder_button(update, ctx, kind, arg)
    elif kind in ("rp", "c"):
        chats_id, _, idx = arg.partition(":")
        snap = recall(ctx, "chats", chats_id)
        if snap is None or not idx.isdigit() or (kind == "c" and int(idx) >= len(snap[2])):
            return await q.message.reply_text("That list is out of date — tap the project again.")
        pc, path, chats = snap
        if kind == "c":
            return await open_project(update, pc, path, chats[int(idx)])
        msg, kb = chats_markup(chats_id, pc, path, chats, int(idx))
        await q.edit_message_text(msg, parse_mode="HTML", reply_markup=kb)
    elif kind[:1] in ("s", "x") and (kind[1:].isdigit() or not kind[1:]):
        await on_session_button(q, kind[0], pc_at(kind[1:]), arg)
    elif kind == "acct":
        await on_account_button(update, ctx, arg)
    elif kind == "gh":
        await on_github_button(update, arg)


async def on_project_button(update: Update, ctx: ContextTypes.DEFAULT_TYPE, kind: str, arg: str) -> None:
    q = update.callback_query
    list_id, _, idx = arg.partition(":")
    pc, listing = recall(ctx, "lists", list_id) or (None, None)
    if kind == "p":
        if pc is None:  # list forgotten (bot restarted / too old): page through a fresh one
            list_id, pc = None, chosen(ctx)
            if pc is None:
                return await show_pcs(update, ctx)
            listing = await pc.call("projects")
        msg, kb = projects_markup(pc, listing, int(idx or 0), ctx, list_id)
        return await q.edit_message_text(msg, parse_mode="HTML", reply_markup=kb)
    known = pc is not None and idx.isdigit() and int(idx) < len(listing["names"])
    folder = await pc.call("folder", name=listing["names"][int(idx)]) if known else None
    if folder is None:
        return await q.message.reply_text("That list is out of date — tap 📂 Projects again.")
    await choose(update, ctx, pc, folder)


async def on_folder_button(update: Update, ctx: ContextTypes.DEFAULT_TYPE, kind: str, fid: str) -> None:
    q = update.callback_query
    pc, path = recall(ctx, "folders", fid) or (None, None)
    if pc is None:
        return await q.message.reply_text("That button is out of date — tap the project again.")
    if kind == "n":
        return await open_project(update, pc, path)
    chats = await pc.call("chats", 40, path=path)
    if not chats:
        return await q.edit_message_text(f"No past chats in {Path(path).name} on {pc.name}.", reply_markup=InlineKeyboardMarkup(
            [[Btn("🆕 New session", callback_data=f"n:{fid}")]]))
    msg, kb = chats_markup(remember(ctx, "chats", (pc, path, chats)), pc, path, chats, 0)
    await q.edit_message_text(msg, parse_mode="HTML", reply_markup=kb)


async def on_session_button(q, kind: str, pc: Pc, session: str) -> None:
    if session not in {s["name"] for s in await pc.call("running")}:
        return await q.message.reply_text("That session is gone — tap 🟢 Sessions again.")
    if kind == "s":
        tail = await pc.call("tail", session=session) or "(no output)"
        return await q.message.reply_html(f"<pre>{html.escape(tail[-3500:])}</pre>")
    await q.edit_message_text(f"⏳ Stopping {session} on {pc.name}… (ends its chats first, up to ~1 min)")
    t0 = time.monotonic()
    await pc.call("stop", 120, names=[session])
    log.info("stopped %s on %s in %.1fs", session, pc.name, time.monotonic() - t0)
    await q.edit_message_text(f"⏹ Stopped {session} on {pc.name}")


async def on_error(update: object, ctx: ContextTypes.DEFAULT_TYPE) -> None:
    offline = isinstance(ctx.error, Offline)
    log.error("update failed: %r", ctx.error, exc_info=None if offline else ctx.error)
    if isinstance(update, Update) and update.effective_message:
        try:
            await update.effective_message.reply_text(f"🔴 {ctx.error}" if offline else f"❌ Something went wrong: {ctx.error}")
        except Exception:  # Telegram itself unreachable: the log line above is all we can do
            pass


def main() -> None:
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(name)s: %(message)s")
    logging.getLogger("httpx").setLevel(logging.WARNING)
    if not ALLOWED:
        log.warning("ALLOWED_USER_IDS is empty: every user is denied (their ids are logged)")
    # concurrent: a Stop waits up to ~1 min for claude to end its chats; don't freeze every other button
    app = Application.builder().token(os.environ["TELEGRAM_BOT_TOKEN"]).concurrent_updates(True).build()
    app.add_handler(CommandHandler("start", cmd_start))
    app.add_handler(CommandHandler("guard", cmd_guard))
    app.add_handler(CallbackQueryHandler(on_guard_button, pattern=r"^fg:"))  # before on_button: first match wins
    app.add_handler(CallbackQueryHandler(on_button))
    app.add_handler(MessageHandler(filters.UpdateType.MESSAGE & filters.TEXT & ~filters.COMMAND, on_text))
    app.add_error_handler(on_error)
    asyncio.run(lead.run(app, PCS))


if __name__ == "__main__":
    main()
