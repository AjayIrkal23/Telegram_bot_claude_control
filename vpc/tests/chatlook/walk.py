"""Drives the real handlers from the commands and presses every button of every page that comes, against fakechat.py. It keeps
each page as it stood, what each press sent to which PC, the popups, and every place in the code that made a button."""
from __future__ import annotations

import asyncio
import os
import re
import sys
from collections import deque
from contextlib import suppress
from pathlib import Path

import telegram

import chatrules
import files_kept
import files_out_ui
import files_ui
import files_work
import moves
import panel
import rare
from fakechat import Chat
from fakefiles import idle
from marks import MARKS
from menu import COMMANDS as MENU
from notes import beside, said
from pcs import PCS
from places import BOT, HELPERS, popups as every_popup, sites
from views import esc
from vpc_menu import COMMANDS as VPC

COMMANDS = [*MENU, *VPC]
TOGETHER = 3  # messages on one picture, where a page is a single message
BROKEN = re.compile(r"did not work|went wrong|had trouble")
MOST = 4000   # taps in one scenario: more than that is a walk that goes round


class Seen:
    """What the runs have met."""

    def __init__(self):
        self.pages, self.presses, self.made, self.by_data, self.refused, self.kinds, self.commands, self.notices = {}, [], set(), {}, [], set(), set(), set()
        self.lines = None       # drawn.Lines of this run
        self.drawn = {}         # every message that the bot sent or changed, also what stood only for a moment

    def watch(self, monkeypatch) -> None:
        """Writes down which calls made each button, and what Telegram would refuse."""
        real, check = telegram.InlineKeyboardButton.__init__, chatrules.check

        def noted(button, *args, **kwargs):
            real(button, *args, **kwargs)
            frame, stack = sys._getframe(1), []
            while frame:
                file = Path(os.path.normpath(frame.f_code.co_filename))   # pytest.ini's path holds "..", and it shows in the frames
                if file.parent == BOT:
                    stack += [s for s in sites() if s["file"] == file.name and s["from"] <= frame.f_lineno <= s["to"]]
                frame = frame.f_back
            self.made |= {s["place"] for s in stack}
            if stack and kwargs.get("callback_data"):
                self.by_data[kwargs["callback_data"]] = next((s for s in stack if s["function"] not in HELPERS), stack[0])["place"]

        def checked(text, markup, *rest):
            try:
                check(text, markup, *rest)
            except Exception as error:
                self.refused.append(f"{error}: {text[:200]!r}")
                raise
            message = {"id": 0, "text": text, "rows": rows(markup)}
            self.drawn.setdefault(key([message]), message)

        monkeypatch.setattr(telegram.InlineKeyboardButton, "__init__", noted)
        monkeypatch.setattr(chatrules, "check", checked)
        # files that come in are gathered and brought without waiting; nothing is left from the run before
        monkeypatch.setattr(files_ui, "GATHER", 0.01)
        monkeypatch.setattr(files_work, "PACE", 0)
        monkeypatch.setattr(files_work, "TELLS", 2)
        for module in (panel, files_ui):
            monkeypatch.setattr(module, "AGAIN", (0, 0, 0))
        monkeypatch.setattr(panel, "NOTE", 0)


def button(one) -> dict:
    data = one.to_dict()
    return {"text": data["text"], "style": data.get("style", ""), "data": data.get("callback_data"),
            "opens": data.get("url") or (data.get("web_app") or {}).get("url") or (data.get("copy_text") or {}).get("text")}


def rows(markup) -> list[list[dict]]:
    return [[button(b) for b in row] for row in markup.inline_keyboard] if markup else []


def messages(chat: Chat) -> list[dict]:
    """The bot's messages as they stand, each with its rows of buttons."""
    return [{"id": ident, "text": m.text, "rows": rows(m.markup)} for ident, m in chat.messages.items() if not m.mine]


def label(page: list, data: str) -> str:
    return next((b["text"] for m in page for row in m["rows"] for b in row if b["data"] == data), data)


def key(page: list) -> tuple:
    """Two pages are one when they differ only in figures."""
    return tuple((re.sub(r"\d+", "0", m["text"]), tuple(re.sub(r"\d+", "0", b["text"]) for row in m["rows"] for b in row)) for m in page)


class Walk:
    def __init__(self, seen: Seen, name: str, pcs: list, broken: bool = False):
        """`broken`: this scenario makes things fail, so a page that says it is right."""
        self.seen, self.name, self.pcs, self.chat, self.broken = seen, name, pcs, Chat(), broken
        self.todo, self.done = deque(), set()
        for memory in (files_ui.UNSAVED, files_work.RUNNING, files_out_ui.SENDING, files_out_ui.LAST, files_kept.TURNS):
            memory.clear()
        PCS.me = PCS.named(pcs[0].name)

    async def settle(self) -> None:
        with suppress(asyncio.TimeoutError):
            await asyncio.wait_for(idle(), 0.3)

    def keep(self) -> list:
        """Notes the chat as a page and lines up its buttons."""
        page = messages(self.chat)
        if page:
            self.seen.pages.setdefault(key(page), {"scenario": self.name, "messages": page, "popup": ""})
        for message in page:
            for one in (b for row in message["rows"] for b in row):
                if one["data"]:
                    self.todo.append((one["data"], message["id"], page))
        return page

    def calls(self) -> list[int]:
        return [len(pc.calls) for pc in self.pcs]

    def since(self, marks: list[int]) -> list[dict]:
        return [{"pc": pc.name, "id": f"vpc:{args['cmd']}" if op == "vpc" else op, "args": (args.get("args") or {}) if op == "vpc" else args}
                for pc, mark in zip(self.pcs, marks) for op, args in pc.calls[mark:] if op != "app_page"]

    def same(self, data: str, before: list) -> tuple:
        """What makes two taps one: a moment and a one-time mark are new with every drawing of the same button."""
        bare = re.sub(r":1\d{9}$", ":now", data)
        for mark in MARKS.kept:
            bare = bare.replace(mark, "mark")
        return bare, re.sub(r"\d+", "0", label(before, data))

    async def press(self, data: str, message: int, before: list) -> None:
        kind = data.split(":")[0]
        # As the listener does it: a tap on a button that names a PC is taken by the bot of that PC, while that one answers.
        if len(parts := data.split(":")) > 1 and (entry := PCS.tagged(parts[1])) and any(p.name == entry.name and p.answers for p in self.pcs):
            PCS.me = entry
        marks, errors, popups = self.calls(), [], []
        try:
            popups = await self.chat.press(data, message if message in self.chat.messages else None)
        except Exception as error:  # noqa: BLE001 - a handler that raises is a finding, the walk goes on
            errors.append(repr(error))
        await self.settle()
        after = self.keep()
        sent = self.since(marks)
        if popups and popups[0]:
            self.seen.notices.add(f"popup:{popups[0]}")
            self.seen.pages.setdefault(("popup", re.sub(r"\d+", "0", popups[0])), {"scenario": self.name, "messages": after, "popup": popups[0]})
        errors += [f"an error page: {m['text'][:80]}" for m in after if not self.broken and BROKEN.search(m["text"])]
        errors += [f"a popup of {len(p)} characters" for p in popups if len(p) > 200]
        self.seen.kinds.add(kind)
        self.seen.presses.append({"place": self.seen.by_data.get(data, f"route:{kind}"), "scene": self.name, "label": label(before, data), "data": data, "sent": sent,
                                  "popup": popups, "dead": not popups and not sent and key(after) == key(before), "console": errors,
                                  "before": key(before), "after": key(after)})

    async def empty(self) -> None:
        while self.todo:
            data, message, page = self.todo.popleft()
            once = self.same(data, page)
            if once not in self.done:
                self.done.add(once)
                assert len(self.done) < MOST, f"the walk of {self.name} does not end: {once}"
                await self.press(data, message, page)
        await self.settle()

    async def typed(self, text: str) -> None:
        with suppress(Exception):
            await self.chat.type(text)
        await self.settle()
        self.keep()

    async def run(self) -> None:
        for command, _ in COMMANDS:
            try:
                await self.chat.command(f"/{command}")
            except Exception as error:  # noqa: BLE001
                self.seen.refused.append(f"/{command}: {error!r}")
                continue
            self.seen.commands.add(f"command:/{command}")
            await self.settle()
            self.keep()
        await self.empty()
        for move in (moves.words, moves.sends, moves.absent, moves.beside):
            await move(self)

    async def notices(self) -> None:
        """What comes without a tap: each message of vpc-root, with its buttons pressed; what the bot says by itself; the rare pages."""
        await self.chat.command("/start")
        for note in said(self.pcs[0].name):
            self.seen.notices.add(f"notice:{note['name']}")
            if note["push"]:
                continue
            rows = [[telegram.InlineKeyboardButton.de_json(b, None) for b in row] for row in note["buttons"] or []]
            for one in [b for row in rows for b in row if b.callback_data]:
                self.chat.messages.clear()          # the panel has pictures of its own: here the message is what is looked at
                ident = self.chat._add(note["text"], telegram.InlineKeyboardMarkup(rows), old=False, fixed=False, mine=False, kw={})
                await self.press(one.callback_data, ident, self.keep())
                its = {b.callback_data for row in rows for b in row}
                self.todo = deque(waiting for waiting in self.todo if waiting[0] not in its)
                await self.empty()                  # what the tap has put in the place of the message
        own = panel.panel_for(self.chat.ctx, 1)
        spoken = beside(self.pcs[0].name)
        self.seen.notices |= set(spoken)
        # as listen_tell.py and panel.finish send them; the rare pages stand in the chat as a panel does
        await self.together([(panel.notify, (self.chat, own, esc(text))) for text in spoken.values()])
        await self.together([(panel.notify, (self.chat, own, text, tuple(rows))) for text, rows in rare.notes()])
        await self.together([(self.chat.send_message, (1, text, telegram.InlineKeyboardMarkup(rows))) for text, rows in rare.pages()])
        waits = [text for text in every_popup() if f"popup:{text}" not in self.seen.notices]
        for i in range(0, len(waits), TOGETHER * 2):
            self.seen.pages[("popups", i)] = {"scenario": "popups", "messages": [], "popup": "", "popups": waits[i:i + TOGETHER * 2]}
        self.seen.notices |= {f"popup:{text}" for text in waits}

    async def together(self, sent: list) -> None:
        """A few messages below each other make one picture."""
        for i in range(0, len(sent), TOGETHER):
            self.chat.messages.clear()
            for send, args in sent[i:i + TOGETHER]:
                assert await send(*args), args
            self.keep()
        self.todo.clear()                           # the walk has pressed these buttons on the pages that a tap leads to
