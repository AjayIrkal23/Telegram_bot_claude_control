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

import httpx
from telegram import InlineKeyboardButton as Btn, InlineKeyboardMarkup, LinkPreviewOptions
from telegram.error import BadRequest, NetworkError, RetryAfter, TelegramError

from sweep import dismiss, left, sweep  # noqa: F401 - contracts 30.3 name `panel.left`
from tasks import TASKS, background, later  # noqa: F401 - the tests wait for panel.TASKS

log = logging.getLogger("claude-rc-bot")
STATE = Path.home() / ".cache/claude-rc-bot.panel.json"
PLAIN = {"parse_mode": "HTML", "link_preview_options": LinkPreviewOptions(is_disabled=True)}
GONE = ("message to edit not found", "message can't be edited", "message_id_invalid")
TRIES, LONGEST_WAIT = 3, 30      # attempts at one page; a longer flood wait than this is given up
PAUSE = 1                        # seconds before a page is tried again after an error of the network
SOON = 1.2                       # an answer that takes longer than this gets a "◐" page first
AGAIN = (0, 2, 10, 60, 300, 900)  # pauses before the end of a work is told (again)
NOTE = 30                        # how long a message stays that only says that something went well
OWED = 10                        # how many ends that could not be told are remembered, the newest
# what of a panel outlives a restart of the bot, and of which kind: a damaged state file must not stop it
KINDS = {"message": int, "pc": str, "login": list, "cleared": bool, "notices": list, "doomed": list, "below": int, "waits": list,
         "told": dict, "owed": list}


def _saved() -> dict:
    try:
        data = json.loads(STATE.read_text())
    except (OSError, ValueError):
        return {}
    return {chat: kept for chat, kept in data.items() if isinstance(kept, dict)} if isinstance(data, dict) else {}


class Panel:
    def __init__(self, chat: int, **kept):
        self.chat = chat
        self.message: int | None = None      # the panel
        self.pc: str | None = None           # the PC he is on: typed words search its projects
        self.login: list | None = None       # ["email", pc] or ["code", pc, email, state] while a Claude login waits for him
        self.cleared = False                 # the reply keyboard of before has been taken away
        self.notices: list[int] = []         # messages beside the panel
        self.doomed: list[int] = []          # old panels, and what Telegram did not take away: removed when the next panel has been sent
        self.below = 0                       # his messages removed since the panel was sent; more under it means: move it down
        self.waits: list | None = None       # [label, data] of a question he has left open: the first page has its button
        self.told: dict[str, str] = {}       # what is said once -> to which question or page it belongs
        self.owed: list[list] = []           # [text, button rows, silent] of the ends of works that Telegram has not taken yet
        self.__dict__.update({k: v for k, v in kept.items() if isinstance(v, KINDS.get(k, ()))})
        self.sending: list[list] = []        # in memory only: those of owed that are being sent right now
        self.view, self.seq, self.link = "", 0, ""  # in memory only: page shown, its number, the Claude sign-in link
        self.arrived = 0                     # files that he has sent since the start: only the last of several asks
        self.lock = asyncio.Lock()

    def save(self) -> None:
        data = _saved()
        data[str(self.chat)] = {k: getattr(self, k) for k in KINDS}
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


def _never_sent(error: NetworkError) -> bool:
    """Whether a message surely did not reach Telegram: a name look-up or a connection that failed."""
    return isinstance(error.__cause__, (httpx.ConnectError, httpx.ConnectTimeout, httpx.PoolTimeout))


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

    async def show(self, page: tuple[str, list], answer: bool = True, patient: bool = True) -> bool:
        """Draws `page` (text, button rows) in the panel. False: he has moved on, nothing was drawn. patient=False: whoever calls tries again
        after an error of the network."""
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
                except BadRequest as e:                 # before NetworkError, of which it is one
                    why = str(e).lower()
                    if "not modified" in why:
                        news = "Nothing new" if self.again else ""
                        break
                    if not left or not any(g in why for g in GONE):
                        raise
                    self.panel.message = None           # deleted or too old to edit: a new one at the bottom
                except NetworkError as e:               # an edit may be tried again, a new message could come twice
                    if not left or not patient or (self.panel.message is None and not _never_sent(e)):
                        raise
                    await asyncio.sleep(PAUSE)
        if answer:
            await self.toast(news)
        return True

    async def _draw(self, text: str, markup: InlineKeyboardMarkup) -> None:
        p = self.panel
        if p.message is not None:
            await self.bot.edit_message_text(text, chat_id=p.chat, message_id=p.message, reply_markup=markup, **PLAIN)
            return
        p.message, p.below = (await self.bot.send_message(p.chat, text, reply_markup=markup, **PLAIN)).message_id, 0
        p.save()
        old, p.doomed = p.doomed, []
        await sweep(self.bot, p, *old)
        p.save()


async def soon(screen: Screen, job, waiting: tuple[str, list]):
    """The result of `job`; when that takes a while, the page `waiting` is shown meanwhile."""
    task = asyncio.ensure_future(job)
    if not (await asyncio.wait({task}, timeout=SOON))[0]:
        with suppress(TelegramError):       # a picture that is missed must not cost him the answer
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
            background(later(life, lambda: dismiss(bot, panel, sent.message_id)))
        return True
    return False


async def finish(screen: Screen, page: tuple[str, list], bad: bool = False, note: tuple | None = None, life: float | None = None,
                 wait: bool = True) -> None:
    """The end of a work that ran by itself: in the panel, or beside it when he has moved on. Told again while Telegram does not take it,
    and written down as owed, so that a later tap still tells it, also after a restart. bad: he has to see it, so the message sounds, stays
    and has the buttons of the page. note, life: (text, button rows) of the message in place of the page's, and for how long it stays.
    wait=False is for a tap: it waits for the first try only, so that neither he nor a stop of the bot is held up."""
    text, rows = note or (page[0], page[1][:-1] if bad else [])
    news, life = [text, [[b.to_dict() for b in row] for row in rows], not bad], (0 if bad else NOTE) if life is None else life
    if not await _tell(screen, page, news, rows, life):
        again = _tell_again(screen, page, news, rows, life)
        await again if wait else background(again)


async def _tell(screen: Screen, page: tuple[str, list], news: list, rows, life: float) -> bool:
    """One try. What Telegram does not take is written down, once however often it is tried."""
    panel = screen.panel
    panel.sending.append(news)
    try:
        if await screen.show(page, patient=False) or await notify(screen.bot, panel, news[0], tuple(rows), life=life, silent=news[2]):
            _told(panel, news)
            return True
    except TelegramError as e:
        log.warning("the end of a work was not shown yet: %s", e)
    finally:
        panel.sending.remove(news)
    if news not in panel.owed:
        panel.owed = [*panel.owed, news][-OWED:]
        panel.save()
    return False


async def _tell_again(screen: Screen, page: tuple[str, list], news: list, rows, life: float) -> None:
    for pause in AGAIN[1:]:
        await asyncio.sleep(pause)
        if news not in screen.panel.owed:       # a tap in between has told it beside the panel: what says "working" goes too
            with suppress(TelegramError):
                await screen.show(page)
            return
        if await _tell(screen, page, news, rows, life):
            return


def _told(panel: Panel, news: list) -> None:
    if news in panel.owed:
        panel.owed.remove(news)
    panel.save()


async def tell_owed(bot, panel: Panel, owed: list[list]) -> None:
    """What finish() could not say, now that he is there and Telegram may answer again. owed: what was owed before he came."""
    for news in owed:
        if news in panel.sending or news not in panel.owed:
            continue
        panel.sending.append(news)
        try:
            text, rows, silent = news
            keys = tuple([Btn.de_json(b, None) for b in row] for row in rows)
            if await notify(bot, panel, text, keys, life=NOTE if silent else 0, silent=silent):
                _told(panel, news)
        except (TypeError, ValueError, KeyError, AttributeError):   # junk in the state file
            _told(panel, news)
        finally:
            panel.sending.remove(news)
