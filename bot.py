"""Telegram bot: list ~/CODE_FILES projects, tap one -> new Claude Code Remote Control session there,
or resume one of its past chats (picked by title) with Remote Control on.

Env (see .env.example): TELEGRAM_BOT_TOKEN, ALLOWED_USER_IDS, DENY_TEXT, PROJECTS_ROOT, CLAUDE_CMD,
FACE_GUARD_URL (the face-guard daemon behind the 🛡 Face Guard button, /guard and the daemon's fg:* alert buttons).
Only ALLOWED_USER_IDS may use it; anyone else gets DENY_TEXT and their id is logged (that is how
you find your own id the first time).
"""
from __future__ import annotations

import asyncio
import html
import itertools
import logging
import os
import re
import shlex
import time
from collections import defaultdict
from pathlib import Path

from telegram import InlineKeyboardButton as Btn, InlineKeyboardMarkup, KeyboardButton, ReplyKeyboardMarkup, Update
from telegram.error import BadRequest
from telegram.ext import Application, CallbackQueryHandler, CommandHandler, ContextTypes, MessageHandler, filters

import face_guard
import sessions
from history import Chat, list_chats
from projects import list_projects, page, resolve_project

log = logging.getLogger("claude-rc-bot")
ROOT = Path(os.environ.get("PROJECTS_ROOT", str(Path.home() / "CODE_FILES")))
ALLOWED = {int(x) for x in os.environ.get("ALLOWED_USER_IDS", "").replace(" ", "").split(",") if x}
# --spawn preset: without it the first run of each project stops at an interactive "same-dir or worktree?" prompt.
# No --no-create-session-in-dir: the server pre-creates one chat session, so there is something to type in at once.
CLAUDE_CMD = shlex.split(os.environ.get("CLAUDE_CMD", "claude remote-control --spawn same-dir"))
PAGE, CHAT_PAGE = 20, 8
URL_WAIT = 30  # seconds a start waits for claude to print its link
LIST, HOME, RUNNING, GUARD = "📂 Projects", "🏠 Claude at ~", "🟢 Sessions", "🛡 Face Guard"
MENU = ReplyKeyboardMarkup([[KeyboardButton(LIST), KeyboardButton(HOME), KeyboardButton(RUNNING)],
                            [KeyboardButton(GUARD)]], resize_keyboard=True)
# fg:<action> -> (POST path or None for a plain refresh, first line of the reply); fg:lock / fg:unlock are also
# the callback_data of the buttons the face-guard daemon puts on its own Telegram alerts
GUARD_ACTIONS = {"lock": ("/api/lock", "🔒 Lock sent."), "unlock": ("/api/unlock", "🔓 Unlock sent."),
                 "status": (None, "")}


DENY_TEXT = os.environ.get("DENY_TEXT", "Not allowed.")
KEEP_LISTS = 30                      # lists/folders/chat lists remembered per chat (older buttons say "out of date")
LIST_IDS = itertools.count(1)
OPENING: defaultdict[str, asyncio.Lock] = defaultdict(asyncio.Lock)  # one open at a time per folder (double taps)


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


def remember(ctx: ContextTypes.DEFAULT_TYPE, kind: str, value) -> str:
    """Id of `value` in this chat's snapshots of `kind` (last KEEP_LISTS kept): buttons carry the id,
    since paths and chat lists don't fit in 64 bytes of callback data."""
    store = ctx.chat_data.setdefault(kind, {})
    key = str(next(LIST_IDS))
    store[key] = value
    for old in list(store)[:-KEEP_LISTS]:
        del store[old]
    return key


def nav_row(prefix: str, n: int, pages: int) -> list[Btn]:
    nav = [Btn("◀", callback_data=f"{prefix}:{n - 1}")] if n > 0 else []
    nav += [Btn(f"{min(n, pages - 1) + 1}/{pages}", callback_data="noop")]
    return nav + ([Btn("▶", callback_data=f"{prefix}:{n + 1}")] if n < pages - 1 else [])


def projects_markup(names: list[str], n: int, ctx: ContextTypes.DEFAULT_TYPE,
                    list_id: str | None = None) -> tuple[str, InlineKeyboardMarkup]:
    """Buttons carry <list id>:<index> into the snapshot shown in THAT message, so a button on an
    older list (or a search result) can never open a project from a newer one."""
    if list_id is None:
        list_id = remember(ctx, "lists", names)
    items, pages = page(names, n, PAGE)
    rows = [[Btn(name[:40], callback_data=f"o:{list_id}:{i}") for i, name in items[k:k + 2]]
            for k in range(0, len(items), 2)]
    return f"<b>{len(names)} projects</b> in {html.escape(str(ROOT))} — tap one to start Claude (Remote Control).\n" \
           "Tip: type part of a name to search.", InlineKeyboardMarkup(rows + [nav_row(f"p:{list_id}", n, pages)])


def ago(ts: float) -> str:
    s = max(0, time.time() - ts)
    return next((f"{int(s // d)}{u}" for d, u in ((86400, "d"), (3600, "h"), (60, "m")) if s >= d), "now")


def chats_markup(chats_id: str, folder: Path, chats: list[Chat], n: int) -> tuple[str, InlineKeyboardMarkup]:
    items, pages = page(chats, n, CHAT_PAGE)
    rows = [[Btn(f"{c.title[:48]} · {ago(c.mtime)}", callback_data=f"c:{chats_id}:{i}")] for i, c in items]
    text = f"<b>{html.escape(folder.name)}</b> — {len(chats)} past chats, newest first. Tap one to resume it."
    return text, InlineKeyboardMarkup(rows + [nav_row(f"rp:{chats_id}", n, pages)])


def resume_cmd(chat_id: str, name: str) -> list[str]:
    """CLAUDE_CMD's flags (--permission-mode …) on the interactive claude with Remote Control on:
    `remote-control` and its --spawn only apply to the standalone server."""
    args, it = [], iter(CLAUDE_CMD[1:])
    for a in it:
        if a == "--spawn":
            next(it, None)
        elif a != "remote-control" and not a.startswith("--spawn="):
            args.append(a)
    return [CLAUDE_CMD[0], *args, "--resume", chat_id, f"--remote-control={name}"]


def session_buttons(name: str) -> InlineKeyboardMarkup:
    return InlineKeyboardMarkup([[Btn("📜 Output", callback_data=f"s:{name}"), Btn("⏹ Stop", callback_data=f"x:{name}")]])


async def cmd_start(update: Update, ctx: ContextTypes.DEFAULT_TYPE) -> None:
    if await allowed(update):
        await update.effective_message.reply_text("Claude control ready.", reply_markup=MENU)


async def on_text(update: Update, ctx: ContextTypes.DEFAULT_TYPE) -> None:
    if not await allowed(update):
        return
    text = update.effective_message.text.strip()
    if text == RUNNING:
        return await show_sessions(update)
    if text == GUARD:
        return await show_guard(update)
    if text == HOME:  # like the desktop terminal icon: Claude in ~ (not a PROJECTS_ROOT child, so no resolve_project)
        return await choose(update, ctx, Path.home())
    names = list_projects(ROOT)
    if text != LIST:  # search
        names = [n for n in names if text.lower() in n.lower()]
        if not names:
            return await update.effective_message.reply_text(f"No project matches “{text}”.")
    msg, kb = projects_markup(names, 0, ctx)
    await update.effective_message.reply_html(msg, reply_markup=kb)


async def show_sessions(update: Update) -> None:
    running = await sessions.list_sessions()
    if not running:
        return await update.effective_message.reply_text("No Claude sessions running.")
    for s in running:
        state = "💀 exited" if s.dead else "🟢 running"
        await update.effective_message.reply_html(f"<b>{html.escape(Path(s.folder).name)}</b> — {state}",
                                                  reply_markup=session_buttons(s.name))


async def choose(update: Update, ctx: ContextTypes.DEFAULT_TYPE, folder: Path) -> None:
    """A tapped folder: already running → say so (one session per folder); else ask new chat or resume."""
    if (s := await sessions.find(folder)) and not s.dead:
        return await open_project(update, ctx, folder)
    fid = remember(ctx, "folders", folder)
    await update.effective_message.reply_html(
        f"<b>{html.escape(folder.name)}</b> — start a new Claude session or resume a past chat?",
        reply_markup=InlineKeyboardMarkup([[Btn("🆕 New session", callback_data=f"n:{fid}"),
                                            Btn("⏪ Resume", callback_data=f"r:{fid}")]]))


async def open_project(update: Update, ctx: ContextTypes.DEFAULT_TYPE, folder: Path, chat: Chat | None = None) -> None:
    what = f"Resuming “{html.escape(chat.title[:60])}” in" if chat else "Starting Claude in"
    msg = await update.effective_message.reply_html(f"{what} <b>{html.escape(folder.name)}</b>…")
    async with OPENING[str(folder)]:  # a 2nd tap waits for the 1st, then finds the session running
        await start_and_report(msg, folder, chat)


async def start_and_report(msg, folder: Path, chat: Chat | None = None) -> None:
    existing = await sessions.find(folder)
    cmd = resume_cmd(chat.id, folder.name) if chat else CLAUDE_CMD + ["--name", folder.name]
    t0 = time.monotonic()
    try:
        # tapping a folder = trusting it: the resumed TUI's trust dialog can't be answered from here, so pre-trust
        # (remote-control's own `Trust …? [y/N]` prompt is answered by wait_for_url)
        await asyncio.to_thread(sessions.trust, folder)
        s = await sessions.start(folder, sessions.in_login_shell(cmd), interactive=chat is not None)
    except Exception as e:  # tmux/claude missing, ~/.claude.json unwritable etc.
        log.warning("start %s failed: %r", folder, e)
        return await msg.edit_text(f"❌ Could not start: {e}")
    url = await sessions.wait_for_url(s.name, URL_WAIT, sessions.RC_URL_RE if chat else sessions.URL_RE)
    now = await sessions.find(folder)
    tail = "" if url or now is None else await sessions.tail(s.name, 15)
    log.info("%s %s → %s in %.1fs%s", "resume" if chat else "new", folder,
             url or ("stopped" if now is None else "exited" if now.dead else "no link"), time.monotonic() - t0,
             f"; pane: {tail[-500:]!r}" if tail else "")
    if now is None:
        return await msg.edit_text(f"⏹ The session for {folder.name} was stopped while starting.")
    if not url and now.dead:
        return await msg.edit_text(f"❌ Claude exited in <b>{html.escape(folder.name)}</b>:\n"
                                   f"<pre>{html.escape(tail[-3500:])}</pre>", parse_mode="HTML")
    if existing and not existing.dead:  # start() reused it: one session per folder
        head = "Already running" + (" — not resumed; Stop it, then resume" if chat else "")
    else:
        head = f"✅ Resumed “{html.escape(chat.title[:60])}”" if chat else "✅ Started"
    body = (f'\n<a href="{html.escape(url)}">Open in Claude</a> — {"the chat" if chat else "a chat session"} is ready.'
            if url else
            f"\nNo link after {URL_WAIT}s — in the Claude app open Code → {html.escape(folder.name)}. "
            f"Its screen:\n<pre>{html.escape(tail[-3000:])}</pre>")
    await msg.edit_text(f"{head}: <b>{html.escape(folder.name)}</b>{body}", parse_mode="HTML",
                        reply_markup=session_buttons(s.name), disable_web_page_preview=True)


async def on_button(update: Update, ctx: ContextTypes.DEFAULT_TYPE) -> None:
    q = update.callback_query
    if not await allowed(update):
        return
    await q.answer()
    kind, _, arg = q.data.partition(":")
    if kind in ("p", "o"):
        list_id, _, idx = arg.partition(":")
        names = ctx.chat_data.get("lists", {}).get(list_id)
        if kind == "p":
            fresh = names is None  # list forgotten (bot restarted / too old): page through a fresh one
            msg, kb = projects_markup(list_projects(ROOT) if fresh else names, int(idx or 0), ctx,
                                      None if fresh else list_id)
            return await q.edit_message_text(msg, parse_mode="HTML", reply_markup=kb)
        try:
            folder = resolve_project(ROOT, (names or [])[int(idx)])
        except (IndexError, ValueError):
            return await q.message.reply_text("That list is out of date — tap 📂 Projects again.")
        await choose(update, ctx, folder)
    elif kind in ("n", "r"):
        folder = ctx.chat_data.get("folders", {}).get(arg)
        if folder is None:
            return await q.message.reply_text("That button is out of date — tap the project again.")
        if kind == "n":
            return await open_project(update, ctx, folder)
        chats = await asyncio.to_thread(list_chats, folder)
        if not chats:
            return await q.edit_message_text(f"No past chats in {folder.name}.", reply_markup=InlineKeyboardMarkup(
                [[Btn("🆕 New session", callback_data=f"n:{arg}")]]))
        msg, kb = chats_markup(remember(ctx, "chats", (folder, chats)), folder, chats, 0)
        await q.edit_message_text(msg, parse_mode="HTML", reply_markup=kb)
    elif kind in ("rp", "c"):
        chats_id, _, idx = arg.partition(":")
        snap = ctx.chat_data.get("chats", {}).get(chats_id)
        if snap is None or not idx.isdigit() or (kind == "c" and int(idx) >= len(snap[1])):
            return await q.message.reply_text("That list is out of date — tap the project again.")
        folder, chats = snap
        if kind == "rp":
            msg, kb = chats_markup(chats_id, folder, chats, int(idx))
            return await q.edit_message_text(msg, parse_mode="HTML", reply_markup=kb)
        await open_project(update, ctx, folder, chats[int(idx)])
    elif kind in ("s", "x"):
        if arg not in {s.name for s in await sessions.list_sessions()}:
            return await q.message.reply_text("That session is gone — tap 🟢 Sessions again.")
        if kind == "s":
            tail = await sessions.tail(arg, 25) or "(no output)"
            return await q.message.reply_html(f"<pre>{html.escape(tail[-3500:])}</pre>")
        await q.edit_message_text(f"⏳ Stopping {arg}… (ends its chats first, up to ~1 min)")
        t0 = time.monotonic()
        await sessions.stop(arg)
        log.info("stopped %s in %.1fs", arg, time.monotonic() - t0)
        await q.edit_message_text(f"⏹ Stopped {arg}")


def guard_buttons() -> InlineKeyboardMarkup:
    return InlineKeyboardMarkup([[Btn("🔒 Lock", callback_data="fg:lock"), Btn("🔓 Unlock", callback_data="fg:unlock"),
                                  Btn("🔄 Refresh", callback_data="fg:status")]])


async def guard_state(head: str = "") -> tuple[str, InlineKeyboardMarkup]:
    """Fresh status text (under `head`) + buttons. Raises face_guard.Unreachable."""
    text = face_guard.status_text(await face_guard.call("GET", "/api/status"))
    return (f"{head}\n{text}" if head else text), guard_buttons()


async def cmd_guard(update: Update, ctx: ContextTypes.DEFAULT_TYPE) -> None:
    if await allowed(update):
        await show_guard(update)


async def show_guard(update: Update) -> None:
    try:
        text, kb = await guard_state()
    except face_guard.Unreachable as e:
        return await update.effective_message.reply_text(f"Face Guard daemon unreachable: {e}")
    await update.effective_message.reply_html(text, reply_markup=kb)


async def on_guard_button(update: Update, ctx: ContextTypes.DEFAULT_TYPE) -> None:
    """fg:lock / fg:unlock / fg:status, from our own message or a daemon alert (text or photo)."""
    q = update.callback_query
    if not await allowed(update):
        return
    await q.answer()
    if learn := re.fullmatch(r"fg:(ok|no):([0-9a-f]{12})", q.data):  # the daemon's "Is this you?" learning photo
        return await on_learning_button(q, *learn.groups())
    path, head = GUARD_ACTIONS.get(q.data.partition(":")[2], (None, None))
    if head is None:
        return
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


async def on_error(update: object, ctx: ContextTypes.DEFAULT_TYPE) -> None:
    log.error("update failed: %r", ctx.error, exc_info=ctx.error)
    if isinstance(update, Update) and update.effective_message:
        try:
            await update.effective_message.reply_text(f"❌ Something went wrong: {ctx.error}")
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
    app.run_polling(drop_pending_updates=True)


if __name__ == "__main__":
    main()
