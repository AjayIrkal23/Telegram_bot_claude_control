"""The list of the PCs on a bot (contracts 26.5): two that write at once, a stranger's line, a refusal, a PC that is taken off."""
import asyncio
import json
import sys
from types import ModuleType, SimpleNamespace

import pytest
from telegram import Bot

import board
import book as books
import peerway
import pcs_list
from fakepcs import entry, listing, pcs, three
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
    told = []

    async def forget(name):
        told.append(name)
        return True

    monkeypatch.setattr(peerway, "forget", forget)
    return told


def run(test):
    async def go():
        async with FakeTelegram() as tg, Bot(TOKEN, base_url=f"{tg.url}/bot") as bot:
            await test(tg, bot)

    asyncio.run(go())


def on_board(tg) -> dict:
    return {row["command"]: json.loads(row["description"]) for row in tg.commands.get(KEY, []) if row["command"].startswith("pc_0") or
            board._data(row) or '"gone"' in row["description"]}


async def settled(*found):
    await asyncio.gather(*(p.again for p in found if p.again))


def alone(name: str, book=None, **over):
    return pcs(entry(name, **over), book=book)


def test_an_entry_fits_in_256_characters_and_stays_right():
    e = entry("laptop", host="a" * 200 + ".example.test", build="2026-12-24.1", token="abcd", listened=NOW)
    text = board.describe(e)
    assert len(text) <= 256 and json.loads(text)["h"] == "" and json.loads(text)["n"] == "laptop"     # a cut address would be wrong
    long = board.describe(entry("ä" * 300))
    assert len(long) <= 256 and set(json.loads(long)["n"]) == {"ä"}
    assert board.entries([{"command": "pc_" + e.id, "description": board.describe(entry("laptop", desktop=False, guard=True))}])[0].desktop is False


def test_a_strangers_line_and_broken_json_are_left_as_they_are():
    async def test(tg, bot):
        foreign = [{"command": "help", "description": "somebody else's"}, {"command": "pc_broken", "description": "{not json"},
                   {"command": "pc_x", "description": '{"n":""}'}]
        tg.commands[KEY] = list(foreign)
        mine = alone("laptop")
        assert await mine.refresh(bot, OWNER, force=True)
        assert tg.commands[KEY][:3] == foreign and len(tg.commands[KEY]) == 4
        assert [e.name for e in mine.all] == ["laptop"] and on_board(tg)[f"pc_{mine.me.id}"]["k"] == mine.me.token != ""
        await settled(mine)

    run(test)


def test_it_is_written_only_when_its_own_line_is_missing_or_different():
    async def test(tg, bot):
        mine = alone("laptop")
        await mine.refresh(bot, OWNER, force=True)
        await settled(mine)
        written = [m for _, m, _ in tg.asked].count("setmycommands")
        await mine.refresh(bot, OWNER, force=True)
        await mine.refresh(bot, OWNER)                     # a second `/start` within a minute does not even read
        assert [m for _, m, _ in tg.asked].count("setmycommands") == written == 1
        assert [m for _, m, _ in tg.asked].count("getmycommands") == 4        # read, before the write, after it, and once more

    run(test)


def test_two_pcs_that_write_at_once_are_both_on_the_list():
    async def test(tg, bot):
        first, second = alone("laptop", since=0), alone("server", since=0)
        await asyncio.gather(first.refresh(bot, OWNER, force=True), second.refresh(bot, OWNER, force=True))
        await settled(first, second)
        await settled(first, second)
        assert sorted(d["n"] for d in on_board(tg).values()) == ["laptop", "server"]
        line = next(r["description"] for r in tg.commands[KEY] if "server" in r["description"])
        first._mine(build="2027-01-01.1")
        await first.refresh(bot, OWNER, force=True)
        await settled(first)
        assert line in [r["description"] for r in tg.commands[KEY]]                 # the other's line, byte for byte

    run(test)


def test_a_line_that_was_written_over_twice_is_put_there_again(monkeypatch):
    """A slower PC lands its stale list after the write and after the second one: a tap for this PC was then "not in your list"."""
    async def test(tg, bot):
        real, writes = board._put, []

        async def put(bot, owner, rows):
            done = await real(bot, owner, rows)
            writes.append(rows)
            tg.commands[KEY] = [] if len(writes) <= 2 else tg.commands[KEY]    # the stale list lands twice
            return done

        monkeypatch.setattr(board, "_put", put)
        mine = alone("laptop")
        await mine.refresh(bot, OWNER, force=True)
        await settled(mine)
        assert [d["n"] for d in on_board(tg).values()] == ["laptop"] and len(writes) == 3

    run(test)


def test_no_more_than_20_pcs():
    async def test(tg, bot):
        many = three()
        tg.commands[KEY] = [{"command": f"pc_{i:08x}", "description": board.describe(entry(f"pc{i}", since=i + 1))} for i in range(20)]
        await many.refresh(bot, OWNER, force=True)
        assert len(on_board(tg)) == 20 and len([e for e in many.all if e.name.startswith("pc")]) >= 19

    run(test)


def test_telegram_without_an_answer_keeps_the_last_list(tmp_path):
    async def test(tg, bot):
        found = three(book=books.Book(tmp_path / "book.sqlite"))
        tg.commands[KEY] = listing(found)
        assert await found.refresh(bot, OWNER, force=True)
        await settled(found)
        tg.bad, tg.hook = set(), ""
        await bot.shutdown()
        tg.quiet(True)
        quiet = Bot(TOKEN, base_url=f"{tg.url}/bot")
        short = quiet._request[1]
        short._client.timeout = 0.2
        assert await found.refresh(quiet, OWNER, force=True) is False
        assert [e.name for e in found.all] == ["girni", "mercy", "studio"]
        again = pcs(entry("girni", shared=True, since=1_700_000_001), book=books.Book(tmp_path / "book.sqlite"))
        assert [e.name for e in again.all] == ["girni", "mercy", "studio"]          # after a restart, before any answer

    run(test)


def test_while_telegram_refuses_the_list_the_names_of_the_settings_and_the_peers_stand_in(monkeypatch, tmp_path):
    common = ModuleType("vpc.common.pcs")
    common.peers = lambda: (SimpleNamespace(name="server", host="s.example.test", system="linux", shared=True),)
    common.others = lambda: ()
    monkeypatch.setitem(sys.modules, "vpc.common.pcs", common)
    import vpc.common
    monkeypatch.setattr(vpc.common, "pcs", common, raising=False)

    async def test(tg, bot):
        tg.bad = {"setmycommands", "getmycommands"}
        monkeypatch.setattr(books, "BOOK", books.Book(tmp_path / "book.sqlite"))
        found = alone("laptop", book=books.BOOK)
        assert await found.refresh(bot, OWNER, force=True)
        assert [(e.name, e.shared) for e in found.all] == [("laptop", False), ("server", True)]          # no `PCS` at all
        found.names = "zeta,mercy=user@host:bot"
        await found.refresh(bot, OWNER, force=True)
        assert [e.name for e in found.all] == ["laptop", "mercy", "server", "zeta"]
        assert await board.forget(bot, OWNER, found.named("zeta").id)
        await found.refresh(bot, OWNER, force=True)
        assert [e.name for e in found.all] == ["laptop", "mercy", "server"]        # taken off: it does not stand in again

    run(test)


def test_a_pc_that_is_taken_off_stays_off_until_it_is_set_up_anew(quick):
    async def test(tg, bot):
        here, there = alone("laptop", since=NOW - 100), alone("server", since=NOW - 50)
        for found in (here, there):
            await found.refresh(bot, OWNER, force=True)
            await settled(found)
        assert await board.forget(bot, OWNER, there.me.id)
        assert on_board(tg)[f"pc_{there.me.id}"] == {"n": "server", "gone": NOW}
        await here.refresh(bot, OWNER, force=True)
        await here.refresh(bot, OWNER, force=True)
        assert [e.name for e in here.all] == ["laptop"] and quick == ["server"]           # told to the app once
        await there.refresh(bot, OWNER, force=True)
        assert there.off and "gone" in on_board(tg)[f"pc_{there.me.id}"]
        assert await board.write(bot, OWNER, there.me) is False
        anew = alone("server", since=NOW + 10)                                           # a new setup
        await anew.refresh(bot, OWNER, force=True)
        await settled(anew)
        assert not anew.off and on_board(tg)[f"pc_{anew.me.id}"]["t"] == NOW + 10

    run(test)


def test_a_mark_that_was_written_over_is_put_there_again_and_goes_after_30_days(monkeypatch):
    async def test(tg, bot):
        here, there = alone("laptop", since=NOW - 100), alone("server", since=NOW - 50)
        for found in (here, there):
            await found.refresh(bot, OWNER, force=True)
            await settled(found)
        before = list(tg.commands[KEY])

        async def overwrite():
            while "gone" not in json.dumps(tg.commands[KEY]):
                await asyncio.sleep(0.005)
            tg.commands[KEY] = before                                   # another PC writes the list it had read

        other = asyncio.create_task(overwrite())
        assert await board.forget(bot, OWNER, there.me.id) and other.done()
        assert "gone" in on_board(tg)[f"pc_{there.me.id}"]
        monkeypatch.setattr(board, "telegram_time", lambda: NOW + board.KEEP_GONE + 1)
        await here.refresh(bot, OWNER, force=True)
        await settled(here)
        assert list(on_board(tg)) == [f"pc_{here.me.id}"]

    run(test)


def test_of_two_with_one_name_the_later_one_loses():
    first, second = entry("laptop", id="aaaa0001", since=1), entry("laptop", id="aaaa0002", since=2)
    early, late = pcs(first, second), pcs(second, first)
    assert not early.loses() and late.loses()
    assert late.tagged("laptop") == first == late.named("laptop") and late.tagged("nothing") is None


def test_me_reads_the_machine_the_build_and_the_settings(tmp_path, monkeypatch):
    (tmp_path / "machine-id").write_text("abc\n")
    (tmp_path / "setup.json").write_text(json.dumps({"at": "2026-12-25T01:00:00+05:30"}))
    (tmp_path / "changes.json").write_text(json.dumps([{"build": "2026-12-25.1", "what": []}]))
    for name, path in (("MACHINE", "machine-id"), ("SETUP", "setup.json"), ("CHANGES", "changes.json")):
        monkeypatch.setattr(board, name, tmp_path / path)
    monkeypatch.setattr(board, "SESSIONS", (tmp_path,))
    monkeypatch.setenv("FACE_GUARD_URL", "")
    mine = board.me("laptop")
    assert len(mine.id) == 8 and mine.id == board.me("other").id and mine.build == "2026-12-25.1"
    assert mine.since == 1798140600 and not mine.guard and not mine.desktop
