"""`pcs_list.py` (contracts 26.5, 27.8): a PC that was taken off stays off, whatever the list says afterwards, until a setup joins it again."""
import asyncio

import pytest
from telegram import Bot

import board
import book as books
import peerway
import pcs_list
from fakepcs import entry, pcs
from faketelegram import FakeTelegram

OWNER = 1
KEY = (f"chat:{OWNER}", "eo")
TOKEN = "1:test"
NOW = 1_800_000_000


@pytest.fixture(autouse=True)
def quick(monkeypatch):
    monkeypatch.setattr(pcs_list, "AGAIN", (0.05, 0.05))
    monkeypatch.setattr(board, "LOOK_AGAIN", 0.05)
    monkeypatch.setattr(board, "telegram_time", lambda: NOW)
    monkeypatch.delenv("PCS", raising=False)

    async def forget(_name):
        return True

    monkeypatch.setattr(peerway, "forget", forget)


def run(test):
    async def go():
        async with FakeTelegram() as tg, Bot(TOKEN, base_url=f"{tg.url}/bot") as bot:
            await test(tg, bot)

    asyncio.run(go())


def pc(name: str, book, since: int):
    return pcs(entry(name, since=since), book=book)


async def read(found, bot):
    assert await found.refresh(bot, OWNER, force=True)
    if found.again:
        await found.again


async def taken_off(tg, bot):
    """laptop takes server off the list, and server reads that."""
    book = books.Book(":memory:")
    here, there = pc("laptop", books.Book(":memory:"), NOW - 100), pc("server", book, NOW - 50)
    for found in (here, there):
        await read(found, bot)
    assert await board.forget(bot, OWNER, there.me.id)
    await read(there, bot)
    assert there.off
    return book, there


def mine(tg, found) -> list[str]:
    return [row["description"] for row in tg.commands.get(KEY, []) if row["command"] == f"pc_{found.me.id}"]


@pytest.mark.parametrize("what", ["empty", "refused", "the mark has aged out"])
def test_what_is_read_afterwards_never_ends_a_removal_also_after_a_restart(what):
    async def test(tg, bot):
        book, there = await taken_off(tg, bot)
        if what == "refused":
            tg.bad = {"getmycommands", "setmycommands"}
        elif what == "empty":
            tg.commands[KEY] = []
        else:
            tg.commands[KEY] = [row for row in tg.commands[KEY] if row["command"] != f"pc_{there.me.id}"]
        await read(there, bot)
        assert there.off
        again = pc("server", book, NOW - 50)        # the bot starts anew: the same setup
        assert again.off
        await read(again, bot)
        tg.bad = set()
        await read(again, bot)
        assert again.off and not any('"t"' in line for line in mine(tg, again)), mine(tg, again)

    run(test)


@pytest.mark.parametrize("first_read_refused", [False, True])
def test_a_new_setup_joins_it_again(first_read_refused):
    async def test(tg, bot):
        book, _ = await taken_off(tg, bot)
        anew = pc("server", book, NOW + 10)
        assert not anew.off
        if first_read_refused:
            tg.bad = {"getmycommands", "setmycommands"}
            await read(anew, bot)
            tg.bad = set()
        await read(anew, bot)
        assert not anew.off and any(f'"t":{NOW + 10}' in line for line in mine(tg, anew)), mine(tg, anew)

    run(test)


def test_a_mark_that_is_found_at_the_first_read_is_not_taken_for_a_join_by_the_next():
    async def test(tg, bot):
        await taken_off(tg, bot)
        fresh = pc("server", books.Book(":memory:"), 0)        # no setup and an empty book, such as a bot run from its folder
        await read(fresh, bot)
        await read(fresh, bot)
        assert fresh.off and not any('"t"' in line for line in mine(tg, fresh)), mine(tg, fresh)

    run(test)


def test_a_single_pc_that_was_never_on_a_list_is_never_off():
    async def test(tg, bot):
        book = books.Book(":memory:")
        alone = pc("girni", book, 0)
        for bad, listed in (({"getmycommands", "setmycommands"}, None), (set(), []), (set(), None)):
            tg.bad = bad
            if listed is not None:
                tg.commands[KEY] = listed
            await read(alone, bot)
            assert not alone.off and not pc("girni", book, 0).off

    run(test)
