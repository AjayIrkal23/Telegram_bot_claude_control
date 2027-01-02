"""A stand-in for one Telegram chat with the bot: a test drives the real handlers by the labels of the buttons. The PCs behind it are in
`fakeside.py`.

The chat keeps its messages the way Telegram does: an edit that changes nothing is refused, a message that is gone or too old
cannot be edited or deleted, and a tap is answered once.
"""
from __future__ import annotations

import asyncio
import html
import re
import tempfile
from datetime import datetime, timezone
from pathlib import Path
from types import SimpleNamespace

from telegram import InlineKeyboardButton as Btn, InlineKeyboardMarkup, ReplyKeyboardRemove
from telegram.error import BadRequest

import bot
import chatfiles
import chatrules
import guard_ui
import vpc_ui
from fakeside import CHATS, FRESH, INFO, OPENED, SESSION, FakePc, fill, folder, known_as, stand  # noqa: F401 - tests take them from here

# never what the live bot of this PC remembers; a test of files takes a folder of its own on top of this
OWN = tempfile.TemporaryDirectory(prefix="fakechat-")
chatfiles.BOOK, chatfiles.QUESTIONS, chatfiles.ALLOWED = (Path(OWN.name, name) for name in ("went.json", "files.json", "folders.json"))


async def on_projects(chat: Chat, pc: str = "mercy") -> None:
    await chat.command("/start")
    await chat.tap(pc)
    await chat.tap("Projects")


class Chat:
    def __init__(self, user: int = 1):
        self.user, self.last, self.messages, self.toasts, self.history, self.fail = user, 100, {}, [], [], {}
        self.ctx = SimpleNamespace(chat_data={}, bot=self)

    def restart(self) -> None:
        """The bot starts again: what it held in memory is gone, the chat is as it was."""
        self.ctx = SimpleNamespace(chat_data={}, bot=self)

    # --- what the bot does (the methods of telegram.Bot that it uses) ---

    def _add(self, text: str, markup=None, **extra) -> int:
        self.last += 1
        self.messages[self.last] = SimpleNamespace(text=text, markup=markup, **extra)
        return self.last

    def _trip(self, method: str) -> None:
        if self.fail.get(method):
            raise self.fail[method].pop(0)

    async def send_message(self, chat_id, text, reply_markup=None, **kw):
        self._trip("send_message")
        removes = isinstance(reply_markup, ReplyKeyboardRemove)
        chatrules.check(text, None if removes else reply_markup, kw.get("parse_mode") == "HTML")
        self.history.append(("send", text))
        return SimpleNamespace(message_id=self._add(text, None if removes else reply_markup, old=False, fixed=removes, mine=False, kw=kw))

    async def edit_message_text(self, text, chat_id=None, message_id=None, reply_markup=None, **kw):
        self._trip("edit_message_text")
        chatrules.check(text, reply_markup, kw.get("parse_mode") == "HTML")
        message = self.messages.get(message_id)
        if message is None:
            raise BadRequest("Message to edit not found")
        if message.fixed:
            raise BadRequest("Message can't be edited")
        if (message.text, chatrules.dicts(message.markup)) == (text, chatrules.dicts(reply_markup)):
            raise BadRequest("Message is not modified: specified new message content is exactly the same")
        self.history.append(("edit", text))
        message.text, message.markup = text, reply_markup

    async def delete_message(self, chat_id, message_id):
        self._trip("delete_message")
        message = self.messages.get(message_id)
        if message is None:
            raise BadRequest("Message to delete not found")
        if message.old:
            raise BadRequest("Message can't be deleted for everyone")
        del self.messages[message_id]

    # --- what he does ---

    def _update(self, message=None, query=None):
        return SimpleNamespace(effective_user=SimpleNamespace(id=self.user, username="u"), callback_query=query,
                               effective_chat=SimpleNamespace(id=1, type="private"),
                               effective_message=query.message if query else message, message=message)

    def _his(self, text: str):
        ident = self._add(text, old=False, fixed=False, mine=True, kw={})

        async def reply_text(reply, **kw):
            self._add(reply, kw.get("reply_markup"), old=False, fixed=False, mine=False, kw=kw)

        return SimpleNamespace(message_id=ident, chat_id=1, text=text, reply_text=reply_text)

    async def command(self, text: str = "/start") -> None:
        await bot.on_command(self._update(self._his(text)), self.ctx)

    async def type(self, text: str) -> None:
        await bot.on_text(self._update(self._his(text)), self.ctx)

    async def send(self, *files) -> None:
        """An album, or files right after each other: the bot gets them side by side. A file is a name of a document, or (kind, name, bytes)."""
        async def one(kind: str = "document", name: str | None = None, size: int | None = 1000):
            message = self._his(name or kind)
            got = SimpleNamespace(file_id=f"id-{message.message_id}", file_name=name, file_size=size)
            message.date = datetime.fromtimestamp(1766460000, timezone.utc)
            setattr(message, kind, [SimpleNamespace(file_id="small", file_size=1), got] if kind == "photo" else got)
            await bot.on_files(self._update(message), self.ctx)
        await asyncio.gather(*(one(name=file) if isinstance(file, str) else one(*file) for file in files))

    def posted(self, *names: str) -> None:
        """What a PC posts with sendMediaGroup or sendDocument, past the bot: messages without buttons under everything."""
        for name in names:
            self._add(name, old=False, fixed=True, mine=False, document=name, kw={})

    async def press(self, data: str, message_id: int | None = None, photo: bool = False) -> list[str]:
        """A tap on a button with `data`, on the panel unless told otherwise. Returns the popups that answered it."""
        ident = message_id or self.panel_id
        shown, popups = self.messages[ident], []

        async def reply(text, **kw):
            self._add(text, kw.get("reply_markup"), old=False, fixed=False, mine=False, kw=kw)

        async def answer(text=None, show_alert=False):
            self._trip("answer")
            assert not popups, "a tap was answered twice"
            popups.append(text or "")
            self.toasts.append(text or "")

        async def edit_message_text(text, **kw):
            await self.edit_message_text(text, message_id=ident, **kw)

        async def edit_message_reply_markup(reply_markup=None):
            shown.markup = reply_markup

        message = SimpleNamespace(message_id=ident, chat=SimpleNamespace(id=1), reply_markup=shown.markup, text=self.text(ident),
                                  photo=(object(),) if photo else None, reply_text=reply, reply_html=reply)
        query = SimpleNamespace(data=data, message=message, answer=answer, edit_message_text=edit_message_text,
                                edit_message_reply_markup=edit_message_reply_markup)
        handler = {"fg:": guard_ui.on_guard_button, "vpc": vpc_ui.on_vpc_button}.get(data[:3], bot.on_button)
        await handler(self._update(query=query), self.ctx)
        return popups

    def root_says(self, text: str, *buttons) -> int:
        """A message that vpc-root sends with the token of the bot, past the bot itself."""
        return self._add(text, InlineKeyboardMarkup([list(buttons), [Btn("OK", callback_data="k")]]), old=False, fixed=False, mine=False, kw={})

    async def tap(self, label: str, message_id: int | None = None) -> list[str]:
        ident = message_id or self.panel_id
        found = [b for b in self.buttons(ident) if b.text == label] or [b for b in self.buttons(ident) if label in b.text]
        assert found, f"no button {label!r} on: {self.text(ident)!r} {self.labels(ident)}"
        assert found[0].callback_data, f"{label!r} is not a button that the bot hears of"
        return await self.press(found[0].callback_data, ident)

    # --- what he sees ---

    @property
    def panel_id(self) -> int:
        """The newest message with buttons that is not a message beside the panel."""
        return max(i for i, m in self.messages.items() if m.markup and "k" not in chatrules.data(m.markup))

    def bot_messages(self) -> list:
        return [m for m in self.messages.values() if not m.mine]

    def his_messages(self) -> list:
        return [m.text for m in self.messages.values() if m.mine]

    def buttons(self, message_id: int | None = None) -> list:
        markup = self.messages[message_id or self.panel_id].markup
        return [b for row in markup.inline_keyboard for b in row] if markup else []

    def labels(self, message_id: int | None = None) -> list[str]:
        return [b.text for b in self.buttons(message_id)]

    def button(self, label: str):
        return next(b for b in self.buttons() if label in b.text)

    def opens(self, label: str) -> str:
        """The address that a button opens as the app inside Telegram."""
        return self.button(label).web_app.url

    def text(self, message_id: int | None = None) -> str:
        """As read on the phone: without the markup."""
        return html.unescape(re.sub(r"<[^>]+>", "", self.messages[message_id or self.panel_id].text))

    def notes(self) -> list[int]:
        return [i for i, m in self.messages.items() if m.markup and "k" in chatrules.data(m.markup)]

    async def until(self, true, seconds: float = 3.0) -> None:
        for _ in range(int(seconds * 100)):
            try:
                if true():
                    return
            except (ValueError, KeyError):  # no panel yet
                pass
            await asyncio.sleep(0.01)
        raise AssertionError("it never happened")
