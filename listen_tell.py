"""What the listener says (to him, to the agent, to `alive.json`, to the log) and hears from the other PCs (contracts 26.2).
A part of `listener.Listener`."""
from __future__ import annotations

import asyncio
import json
import logging
import os
import re
import ssl
import time
import traceback
from contextlib import suppress
from email.utils import parsedate_to_datetime
from types import SimpleNamespace

import httpx
from telegram import Update
from telegram.error import TelegramError

import board
import panel
import views
import whose

log = logging.getLogger("claude-rc-bot")
ALIVE_EVERY = 10
BLIND_AFTER = 300       # seconds of standing by without the list and without a peer link until he is told
SHOWN_WITHIN = 600      # seconds for which a page that a stop kept back is still shown after the start
TOKEN = re.compile(r"\d{5,}:[A-Za-z0-9_-]{30,}")

BROKEN = "{pc} stopped in the middle of: {what}. Look whether it was done."
UNSURE = "It is not certain that this was done: {what}. Look, and send it again if not."
OLD_TAP = "That tap waited while no PC was on. Tap again if it still matters."
OLD = "While no PC was on you sent: {sent}. Send it again if it still matters."
SECRET = "That looked like a secret. It was deleted here and not kept."
NO_CODE = "No login is waiting for a code here."
MOVED = "{name} had the chat and did not take this. If you had just started something there, look whether it was done."
NEW_TOKEN = "get a new token: BotFather, /revoke, then the app, Your PCs, New token."
FOREIGN = "Another program uses the bot of {pc} too and takes messages away. Close it, or " + NEW_TOKEN
BLIND = ("{pc} cannot read the list of your PCs. Another PC of yours or a strange program has the chat now. When none of your PCs answers, "
         "a strange program would read what you send. Then " + NEW_TOKEN)
WEBHOOK = "Another service receives the messages of this bot: {host}. The chat does not work until that ends."
SETUP = "sudo vpc setup"       # shown as code, to be copied, as on every page
TWIN = "Another PC on this bot is called {name} too. Give this one another name: sudo vpc setup."
OFF = "{pc} was taken off the list of this bot. To bring it back: sudo vpc setup."


def scrub_log(token: str):
    """Nothing that looks like a token reaches any log, also not through the text of an exception. Gives back how to take the filter away."""
    before = logging.getLogRecordFactory()

    def clean(text: str) -> str:
        return TOKEN.sub("<token>", text.replace(token, "<token>") if token else text)

    def make(*args, **kwargs):
        record = before(*args, **kwargs)
        try:
            record.msg, record.args = clean(record.getMessage()), ()
        except (TypeError, ValueError):
            record.msg, record.args = clean(f"{record.msg} {record.args}"), ()
        if record.exc_info:
            record.exc_text, record.exc_info = clean("".join(traceback.format_exception(*record.exc_info))).rstrip(), None
        return record

    logging.setLogRecordFactory(make)
    return lambda: logging.setLogRecordFactory(before)


async def server_date(bot) -> float | None:
    """Telegram's own time, from the `Date` of an answer of the Bot API that the application uses."""
    try:
        async with httpx.AsyncClient(timeout=10, verify=ssl.create_default_context()) as client:     # the system's certificates
            answer = await client.get(f"{bot.base_url}/getMe")
        return parsedate_to_datetime(answer.headers["date"]).timestamp()
    except Exception as e:  # noqa: BLE001 - the address holds the token: only the kind of error is named
        log.info("Telegram's time was not read: %s", type(e).__name__)
        return None


class Tells:
    async def say(self, text: str, chat: int | None = None) -> bool:
        """A message beside the panel, with OK; /start removes it. False: Telegram did not take it."""
        chat = chat or self.owner
        kept = panel.panel_for(SimpleNamespace(chat_data=self.app.chat_data[chat]), chat)
        return await panel.notify(self.app.bot, kept, views.esc(text).replace(SETUP, f"<code>{SETUP}</code>"))

    def heard(self) -> None:
        """What another PC has said over the peer link."""
        for name, op in self.app.bot_data.pop("heard", []):
            (self.byes.add if op == "bye" else self.byes.discard)(name)
            if entry := self.pcs.named(name):
                self.quiet_pcs.pop(entry.id, None)

    async def owe(self, text: str, chat: int | None = None) -> None:
        """As `say`, but what Telegram does not take is said later."""
        if not await self.say(text, chat):
            self.unsaid.append((text, chat))

    async def answer_old(self, query: str, chat: int | None) -> None:
        try:
            await self.app.bot.answer_callback_query(query, OLD_TAP, show_alert=True)
        except TelegramError:                   # too old to be answered, or no line
            await self.owe(OLD_TAP, chat)

    def name_old(self) -> None:
        """One answer for what waited; a second one only when there is too much for one message."""
        while self.old_words:
            sent, self.old_words = ", ".join(self.old_words[:50]), self.old_words[50:]
            self.spawn(self.owe(OLD.format(sent=sent)))

    def answer_refusals(self, below: float) -> None:
        """Telegram holds nothing below this any more: the pages for the refused ones are due."""
        for ident in [i for i in self.refusals if i < below]:
            self.spawn(self.show_refusal(ident, *self.refusals.pop(ident)))

    async def show_refusal(self, ident: int, update, entry) -> None:
        await self.absent(self.app, update, entry)
        self.keep_refusal(ident)

    def kept_refusals(self) -> dict:
        return json.loads(self.book.note("refusals") or "{}")

    def keep_refusal(self, ident: int, update=None, entry=None) -> None:
        """A page that is owed stands in the book until it was shown: a stop must not leave a tap without any answer."""
        kept = self.kept_refusals()
        kept.pop(str(ident), None)
        if update is not None:
            raw = update.to_dict()
            for message in (raw.get("message"), raw.get("callback_query", {}).get("message")):
                for part in ("text", "caption", "entities", "reply_markup"):      # not needed for the page, and may hold a link
                    (message or {}).pop(part, None)
            if verb := whose.command(update):       # the page of `/lock` is another one, so the command alone stays
                raw["message"]["text"] = f"/{verb}"
            kept[str(ident)] = [board.telegram_time(), raw, entry.id]
        self.book.note("refusals", json.dumps(kept))

    def load_refusals(self) -> None:
        for ident, (at, raw, pc) in self.kept_refusals().items():
            entry = next((e for e in self.pcs.all if e.id == pc), None)
            if entry and board.telegram_time() - at < SHOWN_WITHIN:
                self.refusals[int(ident)] = (Update.de_json(raw, self.app.bot), entry)
            else:
                self.keep_refusal(int(ident))

    async def tell_due(self) -> None:
        """What was broken off, is not certain or could not be said, until Telegram has the message. Only after it has answered."""
        if self.status in ("waiting", "token"):         # with `foreign` and `webhook` it answers, and takes messages
            return
        for item in list(self.unsaid):
            if await self.say(*item):
                self.unsaid.remove(item)
        for row in list(self.broken):
            if await self.say(BROKEN.format(pc=self.pcs.me.name, what=row[1]), row[2]):
                self.book.told(row[0])
                self.broken.remove(row)
        for ident, what, chat in self.book.doubtful():
            if ident != self.confirming_now and await self.say(UNSURE.format(what=what), chat):
                self.book.told(ident)

    async def tell_board(self) -> None:
        """Once each: a second PC with this name, and that this one was taken off."""
        for key, is_so, text in (("twin_told", self.pcs.loses(), TWIN), ("off_told", self.pcs.off, OFF)):
            if is_so and not self.book.note(key) and await self.say(text.format(name=self.pcs.me.name, pc=self.pcs.me.name)):
                self.book.note(key, "1")

    async def tell_blind(self) -> None:
        """A PC that stands by and could neither read the list nor reach a peer for a while cannot know who has the chat. Said once for
        each such time, which the book keeps over a restart. Sending takes no listening, so the chat does not move."""
        if not self.board_read:
            return                                  # nothing is known yet: the note from before the start stays
        if not self.stands_in() or (self.linked and await self.linked()):
            self.blind_since = None
            if self.book.note("blind_told"):
                self.book.note("blind_told", "")
        elif self.listening or self.pcs.off:        # it has the chat, or it is not one of the PCs any more
            self.blind_since = None
        else:
            self.blind_since = self.clock() if self.blind_since is None else self.blind_since
            if (self.clock() - self.blind_since >= BLIND_AFTER and self.status in ("ok", "foreign") and not self.book.note("blind_told")
                    and await self.pcs.refresh(self.app.bot, self.owner, force=True) and self.stands_in()
                    and await self.say(BLIND.format(pc=self.pcs.me.name))):
                self.book.note("blind_told", "1")

    def set_status(self, status: str, host: str = "") -> None:
        if (status, host) != (self.status, self.webhook):
            self.status, self.webhook = status, host
            self.alive(changed=True)
            self.report()

    def report(self) -> None:
        """For the agent (ctl `bot_state`). `waiting` is only for `alive.json`: the agent knows that state by itself."""
        if not self.state or self.status == "waiting":
            return
        me, bot = self.pcs.me, self.app.bot
        info = {"state": self.status, "id": None, "username": None, "names": [e.name for e in self.pcs.all], "listening": self.listening,
                "old": [e.name for e in self.pcs.all if e.token and me.token and e.token != me.token]}
        with suppress(Exception):       # before the first answer the bot does not know who it is
            info["id"], info["username"] = bot.id, bot.username
        if self.webhook:
            info["webhook"] = self.webhook
        if me.listened:
            info["l"] = me.listened
        self.spawn(self.state(info))

    def alive(self, changed: bool = False) -> None:
        """A sign of life for the setup and `vpc status`: whole or not at all."""
        now = self.clock()
        if not self.alive_path or (not changed and now - self.alive_at < ALIVE_EVERY):
            return
        self.alive_at, username = now, None
        with suppress(Exception):
            username = self.app.bot.username
        body = {"pid": os.getpid(), "at": int(time.time()), "state": self.status, "listening": self.listening, "username": username}
        try:
            self.alive_path.parent.mkdir(mode=0o700, parents=True, exist_ok=True)
            part = self.alive_path.with_suffix(".tmp")
            with os.fdopen(os.open(part, os.O_CREAT | os.O_WRONLY | os.O_TRUNC, 0o600), "w") as file:
                json.dump(body, file)
            part.replace(self.alive_path)
        except OSError as e:
            log.warning("the sign of life was not written: %s", e)

    async def read_date(self) -> None:
        self.dated_at = self.clock()
        if (date := await server_date(self.app.bot)) is not None:
            board.seen(date, self.clock)

    def spawn(self, work) -> None:
        task = asyncio.create_task(work)
        self.beside.add(task)
        task.add_done_callback(self._ended)

    def _ended(self, task: asyncio.Task) -> None:
        self.beside.discard(task)
        if not task.cancelled() and task.exception():
            log.error("what runs beside the listening failed: %r", task.exception(), exc_info=task.exception())
