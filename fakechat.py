"""A stand-in for one Telegram chat with the bot, and for a PC: a test drives the real handlers by the labels of the buttons.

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

from telegram import ReplyKeyboardRemove
from telegram.error import BadRequest

import bot
import chatfiles
import guard_ui
from agent import mark
from pcs import Offline

# never what the live bot of this PC remembers; a test of files takes a folder of its own on top of this
OWN = tempfile.TemporaryDirectory(prefix="fakechat-")
chatfiles.BOOK, chatfiles.QUESTIONS, chatfiles.ALLOWED = (Path(OWN.name, name) for name in ("went.json", "files.json", "folders.json"))

INFO = {"account": "me@example.com (Max)", "logged_in": True, "github": "octo", "sessions": 2, "free_gb": 19, "total_gb": 31, "busy": 12}
FRESH = {**INFO, "account": "nobody (logged out)", "logged_in": False, "github": "", "sessions": 0}
SESSION = {"name": "rc-api", "folder": "/r/api", "label": "api", "dead": False, "since": 1760000000, "url": "https://claude.ai/code/session_A",
           "tail": "> hello\n────────────\n⏺ Done.      right\n"}
OPENED = {"session": "rc-api", "url": "https://claude.ai/code/session_A", "state": "running", "reused": False, "tail": ""}
CHATS = [{"id": f"id{i}", "title": f"chat {i}", "mtime": 0} for i in range(10)]


def folder(label: str, live: dict | None = None) -> dict:
    return {"path": f"/r/{label}", "label": label, "session": live}


def fill(pc, names=("api", "web"), **more) -> None:
    """The answers of a PC with these projects."""
    pc.answers |= {"projects": {"root": "/r", "names": list(names)}, "chats": lambda path: CHATS, "open_chat": OPENED,
                   "find": lambda key: next((folder(n) for n in names if mark(n) == key),
                                            folder("Home folder") if key == "~" else None), **more}


async def on_projects(chat: Chat, pc: str = "mercy") -> None:
    await chat.command("/start")
    await chat.tap(pc)
    await chat.tap("Projects")


class FakePc:
    """A PC that answers from a table; an operation that is not in it means that the PC is offline. An answer may be
    a function of the arguments, or a coroutine function that takes its time."""

    def __init__(self, index: int, name: str, here: bool, **answers):
        self.index, self.name, self.here, self.answers, self.calls = index, name, here, answers, []

    async def call(self, op, wait=20, **args):
        self.calls.append((op, args))
        if op not in self.answers:
            raise Offline(self.name)
        answer = self.answers[op]
        if callable(answer):
            answer = answer(**args)
        if asyncio.iscoroutine(answer):
            answer = await answer
        if isinstance(answer, Exception):
            raise answer
        return answer

    def did(self, op: str) -> list[dict]:
        return [args for name, args in self.calls if name == op]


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
        self.history.append(("send", text))
        removes = isinstance(reply_markup, ReplyKeyboardRemove)
        return SimpleNamespace(message_id=self._add(text, None if removes else reply_markup, old=False, fixed=removes, mine=False, kw=kw))

    async def edit_message_text(self, text, chat_id=None, message_id=None, reply_markup=None, **kw):
        self._trip("edit_message_text")
        message = self.messages.get(message_id)
        if message is None:
            raise BadRequest("Message to edit not found")
        if message.fixed:
            raise BadRequest("Message can't be edited")
        if (message.text, _dicts(message.markup)) == (text, _dicts(reply_markup)):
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
            assert not popups, "a tap was answered twice"
            popups.append(text or "")
            self.toasts.append(text or "")

        async def edit_message_text(text, **kw):
            await self.edit_message_text(text, message_id=ident, **kw)

        async def edit_message_reply_markup(reply_markup=None):
            shown.markup = reply_markup

        message = SimpleNamespace(message_id=ident, chat=SimpleNamespace(id=1), reply_markup=shown.markup,
                                  photo=(object(),) if photo else None, reply_text=reply, reply_html=reply)
        query = SimpleNamespace(data=data, message=message, answer=answer, edit_message_text=edit_message_text,
                                edit_message_reply_markup=edit_message_reply_markup)
        handler = guard_ui.on_guard_button if data.startswith("fg:") else bot.on_button
        await handler(self._update(query=query), self.ctx)
        return popups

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
        return max(i for i, m in self.messages.items() if m.markup and "k" not in _data(m.markup))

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
        return [i for i, m in self.messages.items() if m.markup and "k" in _data(m.markup)]

    async def until(self, true, seconds: float = 3.0) -> None:
        for _ in range(int(seconds * 100)):
            try:
                if true():
                    return
            except (ValueError, KeyError):  # no panel yet
                pass
            await asyncio.sleep(0.01)
        raise AssertionError("it never happened")


def _dicts(markup) -> list[dict]:
    return [b.to_dict() for row in markup.inline_keyboard for b in row] if markup else []


def _data(markup) -> list:
    return [button.get("callback_data") for button in _dicts(markup)]
