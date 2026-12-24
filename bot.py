"""Telegram bot: one panel in the chat for both PCs. Pick a PC, open a project as a new Claude Code Remote Control session
or resume a past chat there, watch and stop sessions, log in to Claude and GitHub, lock the screen with Face Guard, send files
to a PC and take some out of it.

Env (see .env.example): TELEGRAM_BOT_TOKEN, ALLOWED_USER_IDS, DENY_TEXT, PC_NAME, PCS, PROJECTS_ROOT, CLAUDE_CMD,
FACE_GUARD_URL. Only ALLOWED_USER_IDS may use it; anyone else gets DENY_TEXT and their id is logged (that is how you find
your own id the first time).

A button's data is `<kind>:<PC>:<more>`; ROUTES says which page each kind is. Nothing behind a button is kept in memory.
"""
from __future__ import annotations

import asyncio
import logging
import os
from contextlib import suppress

from telegram import Update
from telegram.error import TelegramError
from telegram.ext import Application, ApplicationBuilder, CallbackQueryHandler, CommandHandler, ContextTypes, MessageHandler, filters

import account_ui
import files_out_ui
import files_ui
import github_ui
import guard_ui
import home_ui
import lead
import project_ui
import project_views
import session_ui
import views
from panel import Screen, clear_keyboard, dismiss, panel_for, remove
from pcs import PCS, Offline, Pc
from ui import ALLOWED, allowed, log, pc_named, pc_tagged

# kind -> (the page, how many parts its data has after the PC)
ROUTES = {"m": (home_ui.pc_page, 0), "l": (project_ui.projects, 1), "f": (project_ui.search, 2), "p": (project_ui.project, 1),
          "r": (project_ui.chats, 2), "n": (project_ui.new, 1), "c": (project_ui.resume, 2),
          "ss": (session_ui.listing, 1), "s": (session_ui.show, 1), "o": (session_ui.output, 1),
          "x": (session_ui.ask_stop, 1), "y": (session_ui.stop, 1), "cl": (session_ui.clear, 1),
          "a": (account_ui.show, 0), "al": (account_ui.switch, 0), "sq": (account_ui.ask_old, 1), "so": (account_ui.stop_old, 1),
          "g": (github_ui.show, 0), "gl": (github_ui.login, 0), "gd": (guard_ui.show, 0),
          "fq": (files_ui.ask, 1), "ft": (files_ui.put, 2), "fx": (files_ui.cancel, 1),
          "fl": (files_out_ui.places, 0), "fo": (files_out_ui.folder, 2), "fm": (files_out_ui.mark, 1),
          "fc": (files_out_ui.unmark, 2), "fs": (files_out_ui.send, 0)}
COMMANDS = (("start", "Your PCs"), ("projects", "Projects"), ("sessions", "Running sessions"), ("guard", "Face Guard"))
FILES = (filters.Document.ALL | filters.PHOTO | filters.VIDEO | filters.AUDIO | filters.VOICE | filters.VIDEO_NOTE | filters.ANIMATION)
# the keys of the reply keyboard that the bot had before: until it is taken away, a tap on one arrives as text
OLD_KEYS = {"📂 Projects", "🏠 Claude at ~", "🟢 Sessions", "🛡 Face Guard", "🔑 Account", "🐙 GitHub", "🔁 Switch PC"}


async def guarded(screen: Screen, pc: Pc | None, job) -> None:
    """Runs the job of a page; a PC that does not answer, or an error, becomes a page too."""
    try:
        await job
    except Offline as e:
        log.warning("%s: %s", screen.view, e)
        await screen.show(views.offline(pc.name, screen.view))
    except TelegramError as e:  # Telegram itself is the trouble: a popup if that still works, the log in on_error
        await screen.toast(f"Telegram had trouble: {e}"[:190], alert=True)
        raise
    except Exception as e:  # noqa: BLE001 - whatever failed, he has to see it
        log.error("%s failed: %r", screen.view, e, exc_info=e)
        await screen.show(views.broke(pc.name if pc else "Bot", str(e) or type(e).__name__, screen.view))
    finally:
        await screen.toast()
        screen.panel.save()


async def at_bottom(update: Update, ctx: ContextTypes.DEFAULT_TYPE, command: str) -> None:
    """A command: the panel moves to the bottom of the chat with that page, and his message goes."""
    message = update.effective_message
    panel = panel_for(ctx, message.chat_id)
    panel.login = None
    pc = next((p for p in PCS if p.here), None) if command == "guard" else pc_named(panel.pc)
    await clear_keyboard(ctx.bot, panel)
    panel.move_down()
    notices = []
    if command == "start" or pc is None:
        panel.pc, pc, notices = None, None, list(panel.notices)
        screen = Screen(ctx.bot, panel, "h")
        job = home_ui.home(screen, at_once=True)
    else:
        kind, extra = {"projects": ("l", ":0"), "sessions": ("ss", ":0"), "guard": ("gd", "")}[command]
        screen = Screen(ctx.bot, panel, f"{kind}:{views.tag(pc.name)}{extra}")
        panel.pc = pc.name
        job = ROUTES[kind][0](screen, pc)

    async def tidy() -> None:  # while the panel is already filling: his command and the old messages beside the panel
        await remove(ctx.bot, message.chat_id, message.message_id)
        for notice in notices:
            await dismiss(ctx.bot, panel, notice)

    await asyncio.gather(guarded(screen, pc, job), tidy())


async def on_command(update: Update, ctx: ContextTypes.DEFAULT_TYPE) -> None:
    if await allowed(update):
        await at_bottom(update, ctx, update.effective_message.text.split()[0][1:].split("@")[0].lower())


async def on_text(update: Update, ctx: ContextTypes.DEFAULT_TYPE) -> None:
    """A typed word: the step of a login that waits for it, else a search in the projects of the PC he is on."""
    if not await allowed(update):
        return
    message = update.effective_message
    text = message.text.strip()
    panel = panel_for(ctx, message.chat_id)
    if text in OLD_KEYS:
        panel.cleared = False  # the old keyboard is evidently still there
        return await at_bottom(update, ctx, "start")
    if panel.message and message.message_id > panel.message + panel.below + 1:
        panel.move_down()  # something has arrived under the panel: the answer would be out of sight
    await remove(ctx.bot, message.chat_id, message.message_id)
    panel.below += 1
    if panel.login:
        screen = Screen(ctx.bot, panel, f"al:{views.tag(panel.login[1])}")
        return await guarded(screen, pc_named(panel.login[1]), account_ui.typed(screen, text))
    pc = pc_named(panel.pc)
    if pc is None:
        screen = Screen(ctx.bot, panel, "h")
        return await guarded(screen, None, home_ui.home(screen, note="Tap a PC first, then type a name to search."))
    screen = Screen(ctx.bot, panel, project_views.search_data(views.tag(pc.name), 0, text))
    await guarded(screen, pc, project_ui.projects(screen, pc, "0", text))


async def on_files(update: Update, ctx: ContextTypes.DEFAULT_TYPE) -> None:
    """Files that he sends: one question for all that come together, under them. His messages stay."""
    if not await allowed(update):
        return
    panel = panel_for(ctx, update.effective_message.chat_id)
    if question := await files_ui.take(panel, update.effective_message):
        await files_ui.ask_below(ctx.bot, panel, question, guarded)


async def on_button(update: Update, ctx: ContextTypes.DEFAULT_TYPE) -> None:
    q = update.callback_query
    if not await allowed(update):
        return
    panel = panel_for(ctx, q.message.chat.id)
    if q.data == "z":  # the page counter between the arrows
        return await q.answer()
    if q.data == "k":  # OK under a message beside the panel
        await q.answer()
        return await dismiss(ctx.bot, panel, q.message.message_id)
    panel.message, panel.login = q.message.message_id, None  # a tap elsewhere gives up a half-done login
    kind, *parts = q.data.split(":", 3)
    job, arity = ROUTES.get(kind, (None, 0))
    pc = pc_tagged(parts[0]) if parts else None
    screen = Screen(ctx.bot, panel, q.data, q)
    if kind != "h" and (job is None or pc is None or len(parts) != arity + 1):
        await screen.toast("That button is from before. This is the panel now.")
        kind, screen = "h", Screen(ctx.bot, panel, "h")
    if kind == "h":
        panel.pc = None
        return await guarded(screen, None, home_ui.home(screen))
    panel.pc = pc.name
    await guarded(screen, pc, job(screen, pc, *parts[1:]))


async def on_error(update: object, ctx: ContextTypes.DEFAULT_TYPE) -> None:
    log.error("update failed: %r", ctx.error, exc_info=ctx.error)
    if isinstance(update, Update) and update.callback_query:
        with suppress(TelegramError):  # already answered, or Telegram unreachable: the log line above is all
            await update.callback_query.answer(f"Something went wrong: {ctx.error}"[:190], show_alert=True)


async def set_commands(app: Application) -> None:
    """The "/" menu, set by the bot itself."""
    try:
        await app.bot.set_my_commands(COMMANDS)
    except TelegramError as e:
        log.warning("the command menu was not set: %s", e)


async def on_start(app: Application) -> None:
    await set_commands(app)
    try:
        await files_ui.wake(app, guarded)
    except Exception:  # noqa: BLE001 - a broken file of questions must not keep the bot from starting
        log.exception("the files that wait were not looked at")


def build(builder: ApplicationBuilder) -> Application:
    # concurrent: a Stop waits up to ~1 min for claude to end its chats; don't freeze every other button
    app = builder.concurrent_updates(True).post_init(on_start).build()
    app.add_handler(CommandHandler([name for name, _ in COMMANDS], on_command))
    app.add_handler(CallbackQueryHandler(guard_ui.on_guard_button, pattern=r"^fg:"))  # before on_button: first match wins
    app.add_handler(CallbackQueryHandler(on_button))
    app.add_handler(MessageHandler(filters.UpdateType.MESSAGE & filters.TEXT & ~filters.COMMAND, on_text))
    app.add_handler(MessageHandler(filters.UpdateType.MESSAGE & FILES, on_files))
    app.add_error_handler(on_error)
    return app


def main() -> None:
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(name)s: %(message)s")
    logging.getLogger("httpx").setLevel(logging.WARNING)
    if not ALLOWED:
        log.warning("ALLOWED_USER_IDS is empty: every user is denied (their ids are logged)")
    asyncio.run(lead.run(build(Application.builder().token(os.environ["TELEGRAM_BOT_TOKEN"])), PCS))


if __name__ == "__main__":
    main()
