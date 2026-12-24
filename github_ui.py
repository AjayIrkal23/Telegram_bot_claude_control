"""The chat side of 🐙 GitHub: who a PC is logged in as, and a new login by one-time code (`github.py` does the work on that PC)."""
from __future__ import annotations

import asyncio
import html
import time

from telegram import InlineKeyboardButton as Btn, InlineKeyboardMarkup, Update

from pcs import Offline, Pc
from ui import log, pc_at

PAGE = "https://github.com/login/device"
VALID = 15 * 60  # seconds that GitHub accepts a code
WAITING: set[asyncio.Task] = set()  # not awaited when the bot stops, so a restart does not wait for him


def login_button(pc: Pc, text: str = "🐙 Log in to GitHub") -> Btn:
    return Btn(text, callback_data=f"gh:{pc.index}")


async def show_github(update: Update, pc: Pc) -> None:
    user, name = await pc.call("github", 15), html.escape(pc.name)
    text = (f"GitHub on <b>{name}</b>: logged in as <b>{html.escape(user)}</b>." if user else
            f"GitHub on <b>{name}</b> is not logged in." if user == "" else f"GitHub did not answer on <b>{name}</b>.")
    await update.effective_message.reply_html(
        text, reply_markup=InlineKeyboardMarkup([[login_button(pc, "🔄 Log in again" if user else "🐙 Log in to GitHub")]]))


async def on_github_button(update: Update, arg: str) -> None:
    pc = pc_at(arg)
    msg = await update.callback_query.message.reply_text(f"Asking GitHub for a code for {pc.name}…")
    started = await pc.call("github_login", 50)
    log.info("github login on %s → %s", pc.name, "code" if started["code"] else "no code")
    if not started["code"]:
        return await msg.edit_text(f"❌ gh printed no code:\n<pre>{html.escape(started['screen'][-3000:])}</pre>", parse_mode="HTML")
    await msg.edit_text(f'1. Open <a href="{PAGE}">github.com/login/device</a>, also on the phone.\n'
                        f"2. Enter this code (tap it to copy): <code>{started['code']}</code>\n3. Tap Authorize.\n\n"
                        f"This message changes when <b>{html.escape(pc.name)}</b> is logged in. The code works for 15 minutes.",
                        parse_mode="HTML", disable_web_page_preview=True)
    task = asyncio.create_task(report(msg, pc, started["code"]))
    WAITING.add(task)
    task.add_done_callback(WAITING.discard)


async def report(msg, pc: Pc, code: str) -> None:
    """Waits until he has entered the code, then says how it ended in the same message."""
    end, answer = time.monotonic() + VALID, {"state": "pending"}
    while answer["state"] == "pending" and time.monotonic() < end:
        try:
            answer = await pc.call("github_result", 45, code=code)
        except Offline:
            await asyncio.sleep(5)
    log.info("github login on %s → %s", pc.name, answer["state"])
    again = InlineKeyboardMarkup([[login_button(pc, "🔄 New code")]])
    if answer["state"] == "ok":
        return await msg.edit_text(f"✅ GitHub on {pc.name} is logged in as {answer['user'] or 'your account'}.")
    if answer["state"] == "gone":
        return await msg.edit_text("This code is no longer in use, a newer one took its place.")
    if answer["state"] == "pending":
        return await msg.edit_text(f"The code for {pc.name} has run out, nobody entered it.", reply_markup=again)
    await msg.edit_text(f"❌ The login on {pc.name} did not work:\n<pre>{html.escape(answer['screen'][-3000:])}</pre>", parse_mode="HTML", reply_markup=again)
