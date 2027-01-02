"""The normal ways between two PCs, each with a store, a panel and a memory of its own: the real chatfiles store and `peerway.on_message`, and in
front of it the real check and mailbox of the other agent (vpc/agent/peerops.py, peerbox.py). After every step nothing is lost, saved twice or
asked again."""
import asyncio
import json
from types import SimpleNamespace

import pytest

import bot
import chatfiles
import files_kept
import files_ui
import panel
import peerway
from fakefiles import chatting, idle, pcs  # noqa: F401
from pcs import PCS
from vpc.agent.peerbox import Box
from vpc.agent.peerops import Answers
from vpc.common.protocol import VpcError


class Day:
    """mercy has the chat in the morning. `refused`: what an agent did not take."""

    def __init__(self, chat, folder, patch, mercy, girni):
        self.chat, self.folder, self.pcs = chat, folder, {"mercy": mercy, "girni": girni}
        clock = SimpleNamespace(now=lambda: 1_800_000_000.0, mono=lambda: 0.0)
        self.boxes = {name: Box(SimpleNamespace(clock=clock, pc=name), str(folder / f"box-{name}.json")) for name in self.pcs}
        self.memory = {name: {} for name in self.pcs}
        self.cards = {name: {"bot": {"id": 7}} for name in self.pcs}    # what each has said of itself last
        self.sent, self.refused = [], []
        for pc in self.pcs.values():
            pc.answers["keep_files"] = chatfiles.keep_files
        for target, name in ((chatfiles, "QUESTIONS"), (panel, "STATE"), (PCS, "me")):
            patch.setattr(target, name, getattr(target, name))     # `_at` changes them, and the end of the test puts them back
        patch.setattr(peerway, "question", self._question)
        self.move("mercy")

    def _at(self, name: str) -> None:
        PCS.me = PCS.named(name)
        chatfiles.QUESTIONS, panel.STATE = self.folder / f"{name}.json", self.folder / f"panel-{name}.json"

    def move(self, name: str) -> None:
        """The chat is on `name` from now on: its bot hears the next tap."""
        self._at(name)
        self.chat.ctx = SimpleNamespace(chat_data=self.memory[name], bot=self.chat)
        files_kept.moved_back()

    def power(self, name: str, on: bool) -> None:
        self.pcs[name].linked = on

    async def _question(self, entry, chat_id: int, q: dict):
        to, sender = entry.name, PCS.me.name
        if not self.pcs[to].linked:
            return None
        links = SimpleNamespace(app=None, bot={"id": 7}, cards={sender: self.cards[sender]}, box=self.boxes[to], name=str,
                                listed=lambda: [SimpleNamespace(host=sender, bot_id=7)])
        try:
            await Answers(links).question(sender, {"chat": chat_id, "question": json.loads(json.dumps(q))})
        except VpcError as error:
            self.refused.append((sender, to, q["state"], error.code))
            return None
        item = await self.boxes[to].wait(0)
        app = SimpleNamespace(bot=self.chat, bot_data={}, chat_data={1: self.memory[to]})
        self._at(to)        # nothing below waits for anything, so no other task sees the other PC's store
        try:
            await peerway.on_message(app, PCS, asyncio.Event())(item)
        finally:
            self._at(sender)
        return True

    async def send(self, *names: str) -> None:
        self.sent += names
        await self.chat.send(*names)
        await idle()

    async def save(self, on: str) -> None:
        self.move(on)
        await self.tap(f"Save on {on}")

    async def tap(self, label: str) -> None:
        await self.chat.tap(label)
        await idle()

    def saved(self) -> list[str]:
        return sorted(name for pc in self.pcs.values() for _, name in pc.saved)

    async def settled(self) -> None:
        """Each file is saved once, and a start of each bot, then /start there, ask for none of them."""
        assert self.saved() == sorted(self.sent) and self.refused == []
        here = PCS.me.name
        for name in self.pcs:
            self.memory[name] = {}      # its bot starts again
            self.move(name)
            before = len(self.chat.history)
            await files_ui.wake(SimpleNamespace(bot=self.chat, chat_data={1: self.memory[name]}), bot.guarded)
            await idle()
            assert self.chat.history[before:] == [], name
            assert [q for _, q in chatfiles.questions() if q["state"] != "done"] == [], name
            await self.chat.command("/start")
            await idle()
            assert not [label for label in self.chat.labels() if "where to" in label], name
        self.move(here)


@pytest.fixture
def day(pcs, tmp_path, monkeypatch):
    def run(steps) -> None:
        @chatting
        async def check(chat, mercy, girni):
            await steps(Day(chat, tmp_path, monkeypatch, mercy, girni), chat)
        check(pcs)
    return run


def test_fifteen_questions_in_a_day_saved_here_and_there(day):
    async def steps(day, chat):
        for number in range(1, 16):
            if number in (7, 11):       # one PC is off for two questions: first girni, then mercy
                off = "girni" if number == 7 else "mercy"
                if off == "mercy":
                    day.move("girni")
                day.power(off, False)
            await day.send(*[f"{number}a.txt", f"{number}b.txt"][:1 if number % 3 else 2])
            if number % 5 == 0:
                await day.send(f"{number}late.txt")     # added before he has answered
                assert chat.text().startswith("2 files" if number % 3 else "3 files")
            on = "girni" if number % 2 else "mercy"
            if number in (7, 8, 11, 12):
                on = "mercy" if number < 9 else "girni"
                assert f"go to {'girni' if number < 9 else 'mercy'} and send" in chat.text()
            if number in (6, 9):
                day.pcs[on].trouble = [RuntimeError(f"The disk of {on} is nearly full.")]
            await day.save(on)
            if number == 6:
                await day.tap("Try again")
            if number == 9:             # one file failed: it goes to the other PC
                await day.tap("Somewhere else")
                await day.save("mercy" if on == "girni" else "girni")
            if number in (8, 12):
                day.power("girni" if number == 8 else "mercy", True)
            await day.settled()
        assert len(day.sent) == 23 and day.pcs["mercy"].saved and day.pcs["girni"].saved

    day(steps)


def test_a_file_that_the_other_pc_saved_is_named_with_that_pc(day):
    """Both fail on mercy, a.txt then arrives on girni and b.txt fails there, b.txt then goes to mercy."""
    async def steps(day, chat):
        await day.send("a.txt", "b.txt")
        day.pcs["mercy"].trouble = [RuntimeError("no room"), RuntimeError("no room")]
        await day.save("mercy")
        await day.tap("Somewhere else")
        day.pcs["girni"].trouble = [None, RuntimeError("no room")]
        await day.save("girni")
        await day.tap("Somewhere else")
        await day.save("mercy")
        assert "✓ 1 file is on mercy in" in chat.text() and "✓ a.txt is on girni." in chat.text()
        await day.settled()

    day(steps)


def test_a_pc_that_was_off_while_the_other_saved_says_that_the_file_may_be_there(day):
    """The one end that never arrives: it is not asked for by itself, and on a tap the page says where the file may be."""
    async def steps(day, chat):
        await day.send("a.txt")
        day.power("mercy", False)
        await day.save("girni")
        day.power("mercy", True)
        day.memory["mercy"] = {}
        day.move("mercy")
        before = len(chat.history)
        await files_ui.wake(SimpleNamespace(bot=chat, chat_data={1: day.memory["mercy"]}), bot.guarded)
        await idle()
        assert chat.history[before:] == []
        await chat.command("/start")
        await day.tap("where to?")
        assert "It may be on girni already." in chat.text() and day.saved() == ["a.txt"]
        await day.tap("Cancel")
        await day.settled()

    day(steps)
