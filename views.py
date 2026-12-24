"""Texts and buttons of the bot's messages. Every button names its PC, or a remembered value that holds it."""
from __future__ import annotations

import html
import time
from pathlib import Path

from telegram import InlineKeyboardButton as Btn, InlineKeyboardMarkup
from telegram.ext import ContextTypes

from github_ui import login_button
from pcs import Pc
from projects import page
from ui import nav_row, remember

PAGE, CHAT_PAGE = 20, 8


def bold(text: str) -> str:
    return f"<b>{html.escape(text)}</b>"


def card(pc: Pc, info: dict) -> tuple[str, InlineKeyboardMarkup]:
    n = info["sessions"]
    rows = [[Btn(f"▶ Control {pc.name}", callback_data=f"pc:{pc.index}")]]
    if not info["logged_in"]:
        rows.append([Btn("🔑 Log in to Claude", callback_data=f"acct:switch:{pc.index}")])
    if info["github"] == "":
        rows.append([login_button(pc)])
    github = {"": "GitHub is not logged in", None: "GitHub did not answer"}.get(info["github"], info["github"])
    return (f"🟢 {bold(pc.name)} is online\n"
            f"👤 {html.escape(info['account']) if info['logged_in'] else 'Claude is not logged in yet'}\n"
            f"🐙 {html.escape(github)}\n"
            f"💬 {n or 'no'} Claude session{'' if n == 1 else 's'} open\n"
            f"🧠 {info['free_gb']} of {info['total_gb']} GB memory free, processor {info['busy']} % busy"), InlineKeyboardMarkup(rows)


def projects_markup(pc: Pc, listing: dict, n: int, ctx: ContextTypes.DEFAULT_TYPE,
                    list_id: str | None = None) -> tuple[str, InlineKeyboardMarkup]:
    """Buttons carry <list id>:<index> into the snapshot shown in THAT message, so a button on an
    older list (or a search result) can never open a project from a newer one, or on another PC."""
    if list_id is None:
        list_id = remember(ctx, "lists", (pc, listing))
    names = listing["names"]
    items, pages = page(names, n, PAGE)
    rows = [[Btn(name[:40], callback_data=f"o:{list_id}:{i}") for i, name in items[k:k + 2]]
            for k in range(0, len(items), 2)]
    text = (f"🖥 {bold(pc.name)}: <b>{len(names)} projects</b> in {html.escape(listing['root'])} — tap one to start Claude "
            "(Remote Control).\nTip: type part of a name to search.")
    return text, InlineKeyboardMarkup(rows + [nav_row(f"p:{list_id}", n, pages)])


def ago(ts: float) -> str:
    s = max(0, time.time() - ts)
    return next((f"{int(s // d)}{u}" for d, u in ((86400, "d"), (3600, "h"), (60, "m")) if s >= d), "now")


def chats_markup(chats_id: str, pc: Pc, path: str, chats: list[dict], n: int) -> tuple[str, InlineKeyboardMarkup]:
    items, pages = page(chats, n, CHAT_PAGE)
    rows = [[Btn(f"{c['title'][:48]} · {ago(c['mtime'])}", callback_data=f"c:{chats_id}:{i}")] for i, c in items]
    text = f"{bold(Path(path).name)} on {bold(pc.name)} — {len(chats)} past chats, newest first. Tap one to resume it."
    return text, InlineKeyboardMarkup(rows + [nav_row(f"rp:{chats_id}", n, pages)])


def session_buttons(pc: Pc, session: str) -> InlineKeyboardMarkup:
    return InlineKeyboardMarkup([[Btn("📜 Output", callback_data=f"s{pc.index}:{session}"),
                                  Btn("⏹ Stop", callback_data=f"x{pc.index}:{session}")]])
