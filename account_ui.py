"""The chat side of 🔑 Account: which Claude login a PC uses, and the switch to another one (`account.py` does the work on that PC).

chat_data["login"] holds the running switch as (step, index of the PC): step "email" waits for the address, step "code" for the code of the page.
"""
from __future__ import annotations

import html

from telegram import InlineKeyboardButton as Btn, InlineKeyboardMarkup, Update
from telegram.ext import ContextTypes

import account
from pcs import PCS, Pc
from ui import log, menu, pc_at, recall, remember


async def show_account(update: Update, pc: Pc) -> None:
    await update.effective_message.reply_html(
        f"Claude on <b>{html.escape(pc.name)}</b> is logged in as <b>{html.escape(await pc.call('whoami'))}</b>.",
        reply_markup=InlineKeyboardMarkup([[Btn("🔄 Switch account", callback_data=f"acct:switch:{pc.index}")]]))


async def on_account_button(update: Update, ctx: ContextTypes.DEFAULT_TYPE, arg: str) -> None:
    q = update.callback_query
    action, _, value = arg.partition(":")
    if action == "switch":
        pc = pc_at(value)
        ctx.chat_data.update(pc=pc.index, login=("email", pc.index))  # also from the card of a PC without a login
        await q.message.reply_text(f"Type the email of the Claude account to log in to on {pc.name} (a menu button cancels).",
                                   reply_markup=menu(pc))
    elif action == "stopall":
        pc, names = recall(ctx, "stopall", value) or (None, None)
        if pc is None:
            return await q.message.reply_text("That button is out of date — stop sessions from 🟢 Sessions.")
        await q.edit_message_text(f"⏳ Stopping the old sessions on {pc.name}… (up to ~1 min)")
        await pc.call("stop", 120, names=names)  # only the old-account ones
        await q.edit_message_text("⏹ Old-account sessions stopped. Open them again from 📂 Projects: ⏪ Resume "
                                  "keeps the chats, now on the new account.")


async def login_step(update: Update, ctx: ContextTypes.DEFAULT_TYPE, step: tuple[str, int], text: str) -> None:
    """The account switch after 🔄: step "email" starts `claude auth login`, step "code" pastes the page's code."""
    reply = update.effective_message.reply_html
    waits_for, index = step
    pc = PCS[index]
    if waits_for == "email":
        if not account.EMAIL_RE.fullmatch(text):
            return await reply("That is not an email address. Type the account's email, or tap a menu button.")
        msg = await reply(f"Starting the login for {html.escape(text)} on {html.escape(pc.name)}…")
        started = await pc.call("login", 50, email=text)
        log.info("login %s on %s → %s", text, pc.name, "link" if started["url"] else "no link")
        if not started["url"]:
            ctx.chat_data.pop("login", None)
            return await msg.edit_text(f"❌ claude printed no login link:\n<pre>{html.escape(started['screen'][-3000:])}</pre>",
                                       parse_mode="HTML")
        if ctx.chat_data.get("login") != step:  # a menu tap cancelled while claude was starting
            return await msg.edit_text("Cancelled.")
        ctx.chat_data["login"] = ("code", index)
        return await msg.edit_text(
            f'1. <a href="{html.escape(started["url"])}">Open the Claude login</a> (in a private tab if that browser is '
            f"logged in to another account).\n2. Log in as {html.escape(text)}: Claude emails you a code, enter it "
            "on that page, then tap Authorize.\n3. Copy the code the page shows and send it here.\n"
            "An account that is logged in now stays until this succeeds.", parse_mode="HTML", disable_web_page_preview=True)
    if not account.CODE_RE.fullmatch(text):
        return await reply("That doesn't look like the code from the page. Paste it as one message, "
                           "or tap 🔑 Account to start over.")
    msg = await reply("Checking the code…")
    answer = await pc.call("login_code", 50, code=text)
    result, running, tail = answer["result"], answer["running"], html.escape(answer["screen"][-3000:])
    log.info("login code on %s → %s", pc.name, result)
    if result == "pending":
        return await msg.edit_text(f"Still waiting on claude:\n<pre>{tail}</pre>\nSend the code again, or tap "
                                   "🔑 Account to start over.", parse_mode="HTML")
    ctx.chat_data.pop("login", None)
    if result == "gone":
        return await msg.edit_text("No login is waiting any more. Tap 🔑 Account → 🔄 Switch account.")
    if result == "failed":
        return await msg.edit_text(f"❌ Login failed, nothing was changed:\n<pre>{tail}</pre>", parse_mode="HTML")
    note = f"\n{len(running)} running session(s) still use the old account until restarted." if running else ""
    kb = InlineKeyboardMarkup([[Btn(f"⏹ Stop those {len(running)} sessions",
                                    callback_data=f"acct:stopall:{remember(ctx, 'stopall', (pc, running))}")]])
    await msg.edit_text(f"✅ {html.escape(pc.name)} is logged in:\n<pre>{tail}</pre>{note}", parse_mode="HTML",
                        reply_markup=kb if running else None)
