"""Docketrun Assist outside the panel: its two commands in the "/" menu and the menu button of the chat, which opens the app
(ui-chat.md 1 and 4)."""
from __future__ import annotations

import logging
from urllib.parse import quote, urlsplit

from telegram import MenuButtonCommands, MenuButtonWebApp, WebAppInfo
from telegram.error import BadRequest, TelegramError

import agent
import assist
import panel
import peerway
import ui
from pcs import PCS

log = logging.getLogger("claude-rc-bot")
COMMANDS = (("status", "Docketrun Assist on your PCs"), ("lock", "Lock everything"))
SHOWN: dict[int, str] = {}      # user -> the address that his menu button was last given
GONE = 60                       # seconds for which the PC with the chat is off over the peer link before another one takes the button
FOREIGN = "Somebody else had set the menu button of this bot. It is Assist again."


def installed() -> bool:
    """Whether Docketrun Assist is on the PC that this bot runs on."""
    return agent.AGENT_JSON.is_file()


async def _address(mine: dict | None) -> str | None:
    """The host of the page that the button opens. When none loads it stays as it is, or becomes this PC's when nothing was set yet."""
    return await assist.front(mine) or (mine.get("host") if mine and not SHOWN else None)


async def _ours(mine: dict | None) -> set[str]:
    """Every host that one of his PCs could have set."""
    rows = await peerway.rows()
    return {e.host for e in PCS.all if e.host} | {r.get("host") for r in rows} | {(mine or {}).get("host"), await peerway.home()}


async def _foreign(app, user: int, mine: dict | None) -> str | None:
    """The address in the button now, asked of Telegram; None for another kind of button. A stranger's is told to him once."""
    try:
        shown = await app.bot.get_chat_menu_button(chat_id=user)
    except TelegramError:
        return None
    url = getattr(getattr(shown, "web_app", None), "url", None)
    if url and urlsplit(url).hostname not in await _ours(mine):
        await panel.notify(app.bot, panel.panel_for(_Chat(app, user), user), FOREIGN)
        return ""
    return url


class _Chat:
    """What `panel.panel_for` needs of a context."""

    def __init__(self, app, user: int):
        self.chat_data = app.chat_data[user]


async def _set(app, user: int, button, url: str) -> None:
    try:
        await app.bot.set_chat_menu_button(chat_id=user, menu_button=button)
    except BadRequest as e:        # he has never written to the bot: no use in asking at every beat
        log.warning("the menu button of %s was not set: %s", user, e)
    except TelegramError as e:
        log.warning("the menu button was not set yet: %s", e)
        return
    SHOWN[user] = url


async def listening(app, started: bool) -> None:
    """`started`: this PC listens from now on; else a minute has passed. Telegram is only asked when the address changes."""
    if not installed():
        if started and not any(e.host for e in PCS.all):
            for user in ui.ALLOWED:
                await _set(app, user, MenuButtonCommands(), "")
        return
    mine = await assist.page_of(PCS.me)
    if started:
        SHOWN.clear()
        for user in ui.ALLOWED:
            if (url := await _foreign(app, user, mine)) is not None:
                SHOWN[user] = url
    if not (host := await _address(mine)):
        return
    url = f"https://{host}/tg/?pc={quote(PCS.me.name)}"
    for user in ui.ALLOWED:
        if SHOWN.get(user) != url:
            await _set(app, user, MenuButtonWebApp("Assist", WebAppInfo(url)), url)


async def while_gone(app, since: float | None, now: float) -> float | None:
    """On a PC that stands by: the one that had the chat has been off for a minute over the peer link, so this one sets the button to a
    page that loads. Returns since when it is off (infinity: the button is set), None while it is there."""
    if not installed():
        return None
    holder = max((e for e in PCS.all if e.name != PCS.me.name), key=lambda e: e.listened, default=None)
    row = next((r for r in await peerway.rows() if holder and r.get("name") == holder.name), None)
    if not row or row.get("online"):
        return None
    since = now if since is None else since
    if now - since < GONE:
        return since
    await listening(app, True)
    return float("inf")
