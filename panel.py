"""The one message of the chat that every page is drawn in, and the few messages beside it.

A tap, a command or a typed word asks for a page: a `Screen`. Each one takes the next number and only the newest may draw,
so a slow answer never lands on a page he has moved to since. What has to outlive a restart of the bot (which message is the
panel, the PC that typed words search, a half-done Claude login) is kept in STATE.
"""
from __future__ import annotations

import asyncio
import json
import logging
from contextlib import suppress
from pathlib import Path

from telegram import InlineKeyboardButton as Btn, InlineKeyboardMarkup, LinkPreviewOptions, ReplyKeyboardRemove
from telegram.error import BadRequest, RetryAfter, TelegramError, TimedOut

log = logging.getLogger("claude-rc-bot")
STATE = Path.home() / ".cache/claude-rc-bot.panel.json"
PLAIN = {"parse_mode": "HTML", "link_preview_options": LinkPreviewOptions(is_disabled=True)}
GONE = ("message to edit not found", "message can't be edited", "message_id_invalid")
TRIES, LONGEST_WAIT = 3, 30      # attempts at one edit; a longer flood wait than this is given up
SOON = 1.2                       # an answer that takes longer than this gets a "◐" page first
KEYBOARD_LINGER = 3.0            # how long the message that removes the old reply keyboard stays
AGAIN = (0, 2, 10, 60, 300, 900)  # pauses before the end of a work is told (again)
NOTE = 30                        # how long a message stays that only says that something went well
TASKS: set[asyncio.Task] = set()     # not awaited when the bot stops


def background(job) -> None:
    task = asyncio.create_task(job)
    TASKS.add(task)
    task.add_done_callback(TASKS.discard)


def _saved() -> dict:
    try:
        return json.loads(STATE.read_text())
    except (OSError, ValueError):
        return {}


class Panel:
    KEPT = ("message", "pc", "login", "cleared", "notices", "doomed", "below", "waits", "told")

    def __init__(self, chat: int, **kept):
        self.chat = chat
        self.message: int | None = None      # the panel
        self.pc: str | None = None           # the PC he is on: typed words search its projects
        self.login: list | None = None       # ["email", pc] or ["code", pc, email, state] while a Claude login waits for him
        self.cleared = False                 # the reply keyboard of before has been taken away
        self.notices: list[int] = []         # messages beside the panel
        self.doomed: list[int] = []          # old panels: removed when the next one has been sent
        self.below = 0                       # his messages removed since the panel was sent; more under it means: move it down
        self.waits: list | None = None       # [label, data] of a question he has left open: the first page has its button
        self.told: dict[str, str] = {}       # what is said once -> to which question or page it belongs
        self.__dict__.update({k: v for k, v in kept.items() if k in self.KEPT})
        self.view, self.seq, self.link = "", 0, ""  # in memory only: page shown, its number, the Claude sign-in link
        self.arrived = 0                     # files that he has sent since the start: only the last of several asks
        self.lock = asyncio.Lock()

    def save(self) -> None:
        data = _saved()
        data[str(self.chat)] = {k: getattr(self, k) for k in self.KEPT}
        try:
            STATE.parent.mkdir(parents=True, exist_ok=True)
            part = STATE.with_suffix(".tmp")
            part.write_text(json.dumps(data))
            part.replace(STATE)
        except OSError as e:
            log.warning("the panel state was not saved: %s", e)

    def move_down(self) -> None:
        """The next page comes as a new message at the bottom, and this one goes."""
        if self.message:
            self.doomed.append(self.message)
            self.message = None


def panel_for(ctx, chat: int) -> Panel:
    if "panel" not in ctx.chat_data:
        ctx.chat_data["panel"] = Panel(chat, **_saved().get(str(chat), {}))
    return ctx.chat_data["panel"]


async def remove(bot, chat: int, message: int) -> None:
    """Deletes a message of the chat. Telegram refuses that after 48 hours: then the message only loses its buttons."""
    try:
        await bot.delete_message(chat, message)
    except BadRequest:
        with suppress(TelegramError):
            await bot.edit_message_text("An old message of this bot.", chat_id=chat, message_id=message)
    except TelegramError as e:
        log.warning("message %s was not removed: %s", message, e)


class Screen:
    """One request for a page."""

    def __init__(self, bot, panel: Panel, view: str, query=None):
        self.bot, self.panel, self.view, self.query = bot, panel, view, query
        self.again = panel.view == view                 # he is on this page already: a refresh
        panel.view, panel.seq = view, panel.seq + 1
        self.number = panel.seq

    @property
    def current(self) -> bool:
        return self.number == self.panel.seq

    async def toast(self, text: str = "", alert: bool = False) -> None:
        """The popup over the chat, once per tap. Without a text it only ends the spinner of the button."""
        query, self.query = self.query, None
        if query:
            with suppress(TelegramError):               # too old to be answered: the page itself has the news
                await query.answer(text or None, show_alert=alert)

    async def show(self, page: tuple[str, list], answer: bool = True) -> bool:
        """Draws `page` (text, button rows) in the panel. False: he has moved on, nothing was drawn."""
        waits = self.panel.waits if self.view == "h" else None
        rows = [*([[Btn(waits[0], callback_data=waits[1])]] if waits else []), *page[1]]
        text, markup = page[0], InlineKeyboardMarkup(rows) if rows else None
        async with self.panel.lock:
            for left in range(TRIES - 1, -1, -1):
                if not self.current:
                    return False
                news = "Updated" if self.again else ""
                try:
                    await self._draw(text, markup)
                    break
                except RetryAfter as e:                 # the limit for messages and edits is reached
                    if not left or e.retry_after > LONGEST_WAIT:
                        raise
                    await self.toast("Telegram asks to slow down. One moment.")
                    await asyncio.sleep(e.retry_after)
                except TimedOut:                        # an edit may be tried again, a new message would come twice
                    if not left or self.panel.message is None:
                        raise
                except BadRequest as e:
                    why = str(e).lower()
                    if "not modified" in why:
                        news = "Nothing new" if self.again else ""
                        break
                    if not left or not any(g in why for g in GONE):
                        raise
                    self.panel.message = None           # deleted or too old to edit: a new one at the bottom
        if answer:
            await self.toast(news)
        return True

    async def _draw(self, text: str, markup: InlineKeyboardMarkup) -> None:
        p = self.panel
        if p.message is not None:
            await self.bot.edit_message_text(text, chat_id=p.chat, message_id=p.message, reply_markup=markup, **PLAIN)
            return
        p.message, p.below = (await self.bot.send_message(p.chat, text, reply_markup=markup, **PLAIN)).message_id, 0
        old, p.doomed = p.doomed, []
        for message in old:
            await remove(self.bot, p.chat, message)
        p.save()


async def soon(screen: Screen, job, waiting: tuple[str, list]):
    """The result of `job`; when that takes a while, the page `waiting` is shown meanwhile."""
    task = asyncio.ensure_future(job)
    if not (await asyncio.wait({task}, timeout=SOON))[0]:
        await screen.show(waiting, answer=False)
    return await task


async def notify(bot, panel: Panel, text: str, rows: tuple = (), life: float = 0, silent: bool = False) -> bool:
    """A message beside the panel, for what he has to notice while he is elsewhere. OK removes it, so does /start. False: it was not sent."""
    markup = InlineKeyboardMarkup([*rows, [Btn("OK", callback_data="k")]])
    with suppress(TelegramError):
        sent = await bot.send_message(panel.chat, text, reply_markup=markup, disable_notification=silent, **PLAIN)
        panel.notices.append(sent.message_id)
        panel.save()
        if life:
            background(_later(life, lambda: dismiss(bot, panel, sent.message_id)))
        return True
    return False


async def finish(screen: Screen, page: tuple[str, list], bad: bool = False) -> None:
    """The end of a work that ran by itself: in the panel, or beside it when he has moved on. Told again while Telegram does not take it.
    bad: he has to see it, so the message stays and has the buttons of the page."""
    for pause in AGAIN:
        await asyncio.sleep(pause)
        try:
            if await screen.show(page):
                return screen.panel.save()
        except TelegramError as e:
            log.warning("the end of a work was not shown yet: %s", e)
            continue
        if await notify(screen.bot, screen.panel, page[0], tuple(page[1][:-1]) if bad else (), life=0 if bad else NOTE, silent=not bad):
            return


async def _later(seconds: float, job) -> None:
    await asyncio.sleep(seconds)
    await job()


async def dismiss(bot, panel: Panel, message: int) -> None:
    if message in panel.notices:
        panel.notices.remove(message)
        panel.save()
    await remove(bot, panel.chat, message)


async def clear_keyboard(bot, panel: Panel) -> None:
    """Takes the reply keyboard of before away, once: only a new message can do that, so one is sent and deleted again."""
    if panel.cleared:
        return
    with suppress(TelegramError):
        sent = await bot.send_message(panel.chat, "Removing the old keyboard.", reply_markup=ReplyKeyboardRemove(),
                                      disable_notification=True)
        panel.cleared = True
        background(_later(KEYBOARD_LINGER, lambda: remove(bot, panel.chat, sent.message_id)))
