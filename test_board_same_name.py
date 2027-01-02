"""A PC that is set up again under the name of a removed one (contracts 27.8): the mark `gone` is about the PC of before, and the app of a PC
takes another off by its name. Between the app and the bot of each PC stands the real mailbox of the agent (vpc/agent/peerbox.Box)."""
import asyncio
import json
from types import SimpleNamespace

import pytest
from telegram import Bot

import board
import book as books
import pcs_list
import pcs_ui
import peerway
import ui
import views
from fakepcs import entry, pcs
from faketelegram import FakeTelegram
from marks import MARKS
from vpc.agent.peerbox import AGAIN, Box
from vpc.common.files import telegram as api
from vpc.install import telegram as setup

OWNER, TOKEN = 1, "123456789:" + "T" * 35


class Clock:
    at = 1_800_000_000.0

    def now(self) -> float:
        return self.at

    mono = now


class Machine:
    """One PC: its list and book, the mailbox of its agent, the peers of its app, and what its bot has told the app to forget."""

    def __init__(self, world, name: str, ident: str, peers=()):
        self.world, self.peers, self.told = world, set(peers), []
        self.box = Box(SimpleNamespace(clock=world.clock, pc=name), str(world.folder / f"{ident}-forgot.json"))
        self.pcs = pcs(entry(name, id=ident, since=int(world.clock.at)), book=books.Book(world.folder / f"{ident}.sqlite"))
        self.on = peerway.on_message(SimpleNamespace(bot=world.bot, bot_data={}, chat_data={}), self.pcs, asyncio.Event())

    async def minute(self, times: int = 1) -> None:
        """As the listener does it each minute: the list is read, the app hears who is on it (ctl `bot_state`), and what it hands back is done."""
        for _ in range(times):
            self.world.here = self
            await self.pcs.refresh(self.world.bot, OWNER, force=True)
            if self.pcs.again:
                await self.pcs.again
            self.box.done([e.name for e in self.pcs.all], self.peers)
            while message := await self.box.wait(0):
                assert await self.on(message)
            self.world.clock.at += AGAIN + 1


@pytest.fixture
def quick(monkeypatch, tmp_path):
    monkeypatch.setattr(ui, "ALLOWED", {OWNER})
    monkeypatch.setattr(pcs_list, "AGAIN", (0, 0))
    monkeypatch.setattr(board, "LOOK_AGAIN", 0)
    monkeypatch.delenv("PCS", raising=False)
    world = SimpleNamespace(clock=Clock(), folder=tmp_path, here=None, bot=None, patch=monkeypatch)
    monkeypatch.setattr(board, "telegram_time", world.clock.now)
    monkeypatch.setattr(setup, "time", SimpleNamespace(time=world.clock.now))     # `vpc setup --remove` stamps its mark by the clock of the PC

    async def forget(name):                 # ctl `forget`: vpc-root takes the peer off and tells the agent, whose mailbox keeps the name
        world.here.peers.discard(name)
        world.here.told.append(name)
        world.here.box.forgot(name)
        return True

    async def nothing(*_):                  # the first page and the other bots: test_pcs_ui.py
        return []

    monkeypatch.setattr(peerway, "forget", forget)
    monkeypatch.setattr(peerway, "rows", nothing)
    monkeypatch.setattr(pcs_ui, "_first_page", nothing)

    def run(test):
        async def go():
            async with FakeTelegram() as tg, Bot(TOKEN, base_url=f"{tg.url}/bot") as bot:
                monkeypatch.setattr(api, "API", tg.url)
                world.bot = bot
                await test(world, tg)

        asyncio.run(go())

    return run


async def joined(world) -> tuple[Machine, Machine, Machine]:
    """girni, mercy and lab on one list, each with the other two as peers."""
    found = (Machine(world, "girni", "aaaaaaaa", {"mercy", "lab"}), Machine(world, "mercy", "11111111", {"girni", "lab"}),
             Machine(world, "lab", "cccccccc", {"girni", "mercy"}))
    for machine in found:
        await machine.minute()
    for machine in found:
        await machine.minute()
    return found


async def tap_take_off(world, at, name: str) -> None:
    """[Take it off] of the chat (`xf`), drawn by the bot of `at`."""
    world.here = at
    world.patch.setattr(pcs_ui, "PCS", at.pcs)
    await pcs_ui.off_list(SimpleNamespace(bot=world.bot), at.pcs.tagged(views.tag(name)), MARKS.new("xf", name))


async def take_off(world, way: str, girni, old, lab) -> None:
    if way == "setup --remove":             # at that PC itself
        return await asyncio.to_thread(setup.forget, TOKEN, OWNER, old.pcs.me.id)
    await tap_take_off(world, girni if way == "page" else lab, old.pcs.me.name)


def line(tg, ident: str) -> dict:
    return next(json.loads(row["description"]) for row in tg.commands[(f"chat:{OWNER}", "eo")] if row["command"] == f"pc_{ident}")


@pytest.mark.parametrize("way", ["page", "setup --remove"])
def test_the_pc_that_is_set_up_again_stays_on_its_own_list(quick, way):
    async def test(world, tg):
        girni, old, lab = await joined(world)
        await take_off(world, way, girni, old, lab)
        await girni.minute(2)
        anew = Machine(world, "mercy", "22222222")          # Ubuntu installed anew: another machine id, the same name
        await anew.minute(4)
        await girni.minute(2)
        assert not anew.pcs.off and "gone" not in line(tg, "22222222") and "gone" in line(tg, "11111111")
        assert anew.told == [] and anew.pcs.book.note("struck") is None
        assert girni.pcs.named("mercy").id == "22222222"

    quick(test)


@pytest.mark.parametrize("way", ["page", "setup --remove"])
def test_a_third_pc_that_finds_the_old_mark_late_leaves_the_new_pc_alone(quick, way):
    """It was off meanwhile. A forget by name would write a mark on the new one, the third way in which a mark is written."""
    async def test(world, tg):
        girni, old, lab = await joined(world)
        await take_off(world, way, girni, old, lab)
        await girni.minute(2)
        anew = Machine(world, "mercy", "22222222")
        await anew.minute()
        await lab.minute(4)
        await anew.minute(2)
        assert not anew.pcs.off and "gone" not in line(tg, "22222222")
        assert lab.told == [] and lab.peers == {"girni", "mercy"}      # left over (27.8): the old one stays a peer there
        assert any(mark.startswith("11111111@") for mark in json.loads(lab.pcs.book.note("forgot")))

    quick(test)


@pytest.mark.parametrize("drawn_by", ["girni", "girni before it has read the new one", "the new mercy"])
def test_taking_off_the_old_line_while_the_new_pc_is_listed_leaves_the_new_pc(quick, drawn_by):
    """A broken mercy is set up anew while its old line still stands: the setup does not look for the name on the list."""
    async def test(world, tg):
        girni, _, _ = await joined(world)                   # the old mercy does nothing from here on
        anew = Machine(world, "mercy", "22222222")
        await anew.minute()
        if drawn_by != "girni before it has read the new one":
            await girni.minute()
        await tap_take_off(world, anew if drawn_by == "the new mercy" else girni, "mercy")
        for _ in range(3):
            await girni.minute()
            await anew.minute()
        assert not anew.pcs.off and "gone" not in line(tg, "22222222") and "gone" in line(tg, "11111111")
        assert girni.pcs.named("mercy").id == "22222222" and girni.told == anew.told == []

    quick(test)


@pytest.mark.parametrize("way", ["page", "page at the third PC", "setup --remove"])
def test_a_pc_that_really_was_removed_still_goes_also_from_a_third_pc(quick, way):
    async def test(world, tg):
        girni, old, lab = await joined(world)
        await take_off(world, way, girni, old, lab)
        await girni.minute(2)
        await lab.minute(2)
        for other in (girni, lab):
            assert other.pcs.named("mercy") is None and "mercy" in other.told and "mercy" not in other.peers
            assert await other.box.wait(0) is None              # done, and the mailbox is empty again
        await old.minute(2)
        assert old.pcs.off and "gone" in line(tg, "11111111")

    quick(test)
