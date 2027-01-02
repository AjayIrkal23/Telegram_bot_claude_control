"""Telegram bot: one panel in the chat for all your PCs. Open a project as a new Claude Code Remote Control session or resume a past
chat there, watch and stop sessions, log in to Claude and GitHub, lock the screen with Face Guard, send files to a PC and take some out
of it, and look after Docketrun Assist there (status, speed test, paired devices, lock, off).

The settings are read from the file that `agent.load_settings` names (.env.example has them): TELEGRAM_BOT_TOKEN, ALLOWED_USER_IDS,
DENY_TEXT, PC_NAME, PCS, PROJECTS_ROOT, CLAUDE_CMD, FACE_GUARD_URL, GITHUB_SCOPES. Only ALLOWED_USER_IDS may use it; anyone else gets
DENY_TEXT and their id is logged (that is how you find your own id the first time).

A button's data is `<kind>:<PC>:<more>`; ROUTES says which page each kind is. Which PC takes an update is the business of `listener.py`.
"""
from __future__ import annotations

import asyncio
import logging
import os
from contextlib import suppress

import agent

if __name__ == "__main__":
    agent.load_settings()       # before the modules that read the environment when they are imported

from telegram import Update
from telegram.error import BadRequest, TelegramError
from telegram.ext import Application, ApplicationBuilder, CallbackQueryHandler, CommandHandler, ContextTypes, MessageHandler, filters

import account_ui
import files_out_ui
import files_ui
import github_ui
import guard_ui
import home_ui
import pcs_ui
import project_ui
import project_views
import serving
import session_ui
import views
import vpc_menu
import vpc_ui
from menu import COMMANDS, on_listen
from panel import Screen, background, panel_for, tell_owed
from pcs import PCS, Entry, Offline
from sweep import adopt, clear_keyboard, dismiss, sweep
from ui import ALLOWED, allowed, log, pc_named, pc_tagged

# kind -> (the page, how many parts its data has after the PC)
ROUTES = {"m": (home_ui.pc_page, 0), "l": (project_ui.projects, 1), "f": (project_ui.search, 2), "p": (project_ui.project, 1),
          "r": (project_ui.chats, 2), "n": (project_ui.new, 1), "c": (project_ui.resume, 2),
          "ss": (session_ui.listing, 1), "s": (session_ui.show, 1), "o": (session_ui.output, 1),
          "x": (session_ui.ask_stop, 1), "y": (session_ui.stop, 2), "cl": (session_ui.clear, 1),
          "a": (account_ui.show, 0), "al": (account_ui.switch, 0), "sq": (account_ui.ask_old, 1), "so": (account_ui.stop_old, 2),
          "g": (github_ui.show, 0), "gl": (github_ui.login, 0), "gd": (guard_ui.show, 0),
          "fq": (files_ui.ask, 1), "ft": (files_ui.put, 2), "fx": (files_ui.cancel, 1),
          "fl": (files_out_ui.places, 0), "fo": (files_out_ui.folder, 2), "fm": (files_out_ui.mark, 1),
          "fc": (files_out_ui.unmark, 2), "fs": (files_out_ui.send, 0),
          "vs": (vpc_ui.status, 0), "vq": (vpc_ui.speed, 0), "vr": (vpc_ui.speed_now, 1), "vd": (vpc_ui.devices, 0),
          "vdp": (vpc_ui.devices, 1), "vx": (vpc_ui.ask_remove, 1), "vy": (vpc_ui.remove, 2), "vb": (vpc_ui.ask_browsers, 0),
          "vbd": (vpc_ui.remove_browsers, 1), "vc": (vpc_ui.ask_door, 0), "vcd": (vpc_ui.close_door, 1), "vl": (vpc_ui.ask_lock, 0),
          "vk": (vpc_ui.lock, 1), "vo": (vpc_ui.ask_off, 0), "vz": (vpc_ui.turn_off, 1), **pcs_ui.ROUTES}
ABOUT = ("xq", "xf")        # these speak about a PC and are not on it
FILES = (filters.Document.ALL | filters.PHOTO | filters.VIDEO | filters.AUDIO | filters.VOICE | filters.VIDEO_NOTE | filters.ANIMATION)
# the keys of the reply keyboard that the bot had before: until it is taken away, a tap on one arrives as text
OLD_KEYS = {"📂 Projects", "🏠 Claude at ~", "🟢 Sessions", "🛡 Face Guard", "🔑 Account", "🐙 GitHub", "🔁 Switch PC"}


async def guarded(screen: Screen, pc: Entry | None, job) -> None:
    """Runs the job of a page; a PC that does not answer, or an error, becomes a page too."""
    owed = list(screen.panel.owed)  # ends that Telegram did not take earlier: it evidently answers again
    try:
        await job
    except Offline as e:
        log.warning("%s: %s", screen.view, e)
        await screen.show(views.offline(e.name, screen.view))
    except TelegramError as e:
        if not isinstance(e, BadRequest):  # Telegram itself is the trouble: a popup if that still works, the log in on_error
            await screen.toast(f"Telegram had trouble: {e}"[:190], alert=True)
            raise
        log.error("%s: Telegram refuses the page: %s", screen.view, e)  # it answers: he must not be left before "◐ Asking…"
        await screen.show(views.broke(pc and pc.name, f"Telegram did not take this page: {e}", screen.view))
    except Exception as e:  # noqa: BLE001 - whatever failed, he has to see it
        log.error("%s failed: %r", screen.view, e, exc_info=e)
        await screen.show(views.broke(pc and pc.name, str(e) or type(e).__name__, screen.view))
    finally:
        await screen.toast()
        screen.panel.save()
        if owed:
            background(tell_owed(screen.bot, screen.panel, owed))


async def at_bottom(update: Update, ctx: ContextTypes.DEFAULT_TYPE, command: str) -> None:
    """A command: the panel moves to the bottom of the chat with that page, and his message goes."""
    message = update.effective_message
    panel = panel_for(ctx, message.chat_id)
    panel.login = None
    pc = PCS.me if command == "guard" or panel.pc == PCS.me.name else None     # a command reaches the PC that runs this
    await clear_keyboard(ctx.bot, panel)
    panel.move_down()
    notices = []
    if command == "status":  # all PCs at once, whichever he is on
        pc, screen = None, Screen(ctx.bot, panel, "va")
        job = vpc_ui.overview(screen)
    elif command == "lock":  # every PC, at once and unasked: it only takes access away
        pc = PCS.me
        screen = Screen(ctx.bot, panel, f"vl:{views.tag(pc.name)}")
        job = vpc_ui.lock_now(screen, pc)
    elif command == "start" or pc is None:
        panel.pc, pc, notices = None, None, list(panel.notices)
        screen = Screen(ctx.bot, panel, "h")
        job = home_ui.home(screen, at_once=True)
    else:
        kind, extra = {"projects": ("l", ":0"), "sessions": ("ss", ":0"), "guard": ("gd", "")}[command]
        screen = Screen(ctx.bot, panel, f"{kind}:{views.tag(pc.name)}{extra}")
        panel.pc = pc.name
        job = ROUTES[kind][0](screen, pc)

    async def tidy() -> None:  # while the panel is already filling: his command and the old messages beside the panel
        await sweep(ctx.bot, panel, message.message_id)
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
    await sweep(ctx.bot, panel, message.message_id)
    panel.below += 1
    if panel.login:
        screen = Screen(ctx.bot, panel, f"al:{views.tag(panel.login[1])}")
        return await guarded(screen, pc_named(panel.login[1]), account_ui.typed(screen, text))
    pc = PCS.me if panel.pc == PCS.me.name else None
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
    panel.login = None  # a tap elsewhere gives up a half-done login
    adopt(panel, q.message.message_id)
    kind, *parts = q.data.split(":", 3)
    job, arity = ROUTES.get(kind, (None, 0))
    pc = pc_tagged(parts[0]) if parts else None
    screen = Screen(ctx.bot, panel, q.data, q)
    if kind == "va":  # /status refreshed: it is about every PC
        return await guarded(screen, None, vpc_ui.overview(screen))
    if kind != "h" and (job is None or pc is None or len(parts) != arity + 1):
        gone = job is not None and pc is None and len(parts) == arity + 1
        await screen.toast("That PC is not in your list any more." if gone else "That button is from before. Here is the first page.")
        kind, screen = "h", Screen(ctx.bot, panel, "h")
    if kind == "h":
        panel.pc = None
        return await guarded(screen, None, home_ui.home(screen))
    if kind not in ABOUT:
        panel.pc = pc.name
    await guarded(screen, pc, job(screen, pc, *parts[1:]))


async def on_error(update: object, ctx: ContextTypes.DEFAULT_TYPE) -> None:
    log.error("update failed: %r", ctx.error, exc_info=ctx.error)
    if isinstance(update, Update) and update.callback_query:
        with suppress(TelegramError):  # already answered, or Telegram unreachable: the log line above is all
            await update.callback_query.answer(f"Something went wrong: {ctx.error}"[:190], show_alert=True)


async def on_start(app: Application) -> None:
    """What a start wakes, once this PC first listens: the files that wait for an answer and a GitHub code that is waited for."""
    try:
        await files_ui.wake(app, guarded)
    except Exception:  # noqa: BLE001 - a broken file of questions must not keep the bot from starting
        log.exception("the files that wait were not looked at")
    try:
        await github_ui.wake(app)
    except Exception:  # noqa: BLE001 - nor may a GitHub code that is waited for
        log.exception("the GitHub codes that wait were not looked at")


def build(builder: ApplicationBuilder) -> Application:
    # concurrent: a Stop waits up to ~1 min for claude to end its chats; don't freeze every other button
    app = builder.concurrent_updates(True).build()
    # all of them, also where the menu leaves some out: a command that he types must never go unanswered
    app.add_handler(CommandHandler([name for name, _ in (*COMMANDS, *vpc_menu.COMMANDS)], on_command))
    app.add_handler(CallbackQueryHandler(guard_ui.on_guard_button, pattern=r"^fg:"))  # before on_button: first match wins
    app.add_handler(CallbackQueryHandler(vpc_ui.on_vpc_button, pattern=r"^vpc:"))     # under the messages of vpc-root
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
    serving.run(build(serving.builder(os.environ["TELEGRAM_BOT_TOKEN"])), on_listen, on_start)


if __name__ == "__main__":
    main()
