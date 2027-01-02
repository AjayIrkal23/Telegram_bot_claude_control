"""Rules 1 to 3 of contracts 26.2, one test each: the real listener against faketelegram (numbers made small).
The other rules and what goes wrong are in `test_listener_faults.py`."""
import asyncio
import json
import time
from types import SimpleNamespace

import pytest
from telegram import Bot
from telegram.error import NetworkError, TelegramError

import listen_stand
import ui
from fakepcs import entry, pcs
from listenrig import ABSENT, HOLD, TOKEN, Rig, alone, both, looked, run, seed, since, two, until, world  # noqa: F401


def test_rule_1_a_pc_that_stands_by_takes_its_own_at_once_and_nobodys_in_order(world, monkeypatch):
    # Each PC counts its pause from the moment at which it saw the request. Two that see it one look apart can reach their deadlines
    # together and draw the same word twice (26.2 allows that for a request that changes nothing). So both look in step here.
    monkeypatch.setattr(listen_stand, "random", SimpleNamespace(uniform=lambda *_: 1.0))

    async def test(tg):
        girni, mercy = await both(tg, world)
        assert not girni.listening and not mercy.listening and girni.lefts
        await looked(tg, 2)
        tg.say("gps")                                                   # nobody's: the first of the order, after its pause
        await until(lambda: girni.done == ["gps"])
        assert girni.listening and mercy.done == []
        tg.tap("x:mercy:key")                                           # rule 2: handed over, and mercy takes it at once
        await until(lambda: mercy.done == ["x:mercy:key"], ABSENT)
        assert mercy.listening and not girni.listening and girni.done == ["gps"] and girni.absent == []

    run(test)


def test_rule_1_in_place_of_a_pc_that_is_off_and_what_waits_behind_it_is_served(world):
    async def test(tg):
        seed(tg, two("girni"))
        girni = Rig(tg, two("girni"), world).start()
        began = time.monotonic()
        refused = tg.tap("y:mercy:key:mark")
        tg.tap("x:girni:key")
        await until(lambda: girni.done == ["x:girni:key"] and tg.pending() == 0)
        assert girni.absent == [("y:mercy:key:mark", "mercy")] and time.monotonic() - began >= ABSENT
        assert not girni.book.broken() and girni.book.known(refused) and tg.pending() == 0 and girni.listening
        silent = time.monotonic()                                       # within SILENT: refused at once, without standing by
        lefts = girni.lefts
        tg.tap("y:mercy:two:mark")
        await until(lambda: len(girni.absent) == 2, ABSENT / 2)
        assert girni.lefts == lefts and time.monotonic() - silent < ABSENT
        tg.tap("xr:mercy")                                              # its ten seconds again
        await until(lambda: len(girni.absent) == 3)
        assert girni.lefts > lefts
        mercy = Rig(tg, two("mercy"), world).start()
        await asyncio.sleep(ABSENT)
        assert mercy.done == []                                         # what was refused never comes to it

    run(test)


def test_rule_2_only_what_came_before_a_foreign_request_is_confirmed(world):
    async def test(tg):
        seed(tg, two("girni"))
        girni = Rig(tg, two("girni"), world).start()
        tg.say("first")
        await until(lambda: girni.listening and girni.done == ["first"])
        foreign = tg.tap("x:mercy:key")
        await until(lambda: not girni.listening)
        assert [u["update_id"] for _, _, u in tg.queue] == [foreign]     # still there for mercy

    run(test)


def test_a_stop_ends_the_loop_also_when_a_library_swallows_the_cancel(world):
    """Python 3.10: a cancel that meets a library's own deadline can be lost. The service would not end on SIGTERM."""
    async def test(tg):
        rig = await alone(tg, world)
        entered, swallowed = asyncio.Event(), []

        async def deaf():
            entered.set()
            try:
                await asyncio.sleep(3600)
            except asyncio.CancelledError:
                if swallowed:
                    raise
                swallowed.append(1)

        rig.listener.listen = deaf
        await asyncio.wait_for(entered.wait(), 5)
        await asyncio.wait_for(rig.end(), 5)
        assert swallowed

    run(test)


def test_a_change_that_names_nobody_starts_only_after_telegram_has_the_confirming(world):
    async def test(tg):
        rig = await alone(tg, world)
        seen = []

        async def handle(update):
            seen.append(tg.pending())

        rig.handle = handle
        await rig.end()
        rig.start()
        rig.handle = handle
        await until(lambda: rig.listening)
        tg.tap("xf:mercy:mark")
        await until(lambda: seen)
        assert seen == [0]

    run(test)


@pytest.mark.parametrize("how", ["lost answer", "no line"])
def test_a_confirming_that_fails_is_done_once_or_told_as_not_certain(world, how):
    async def test(tg):
        rig = await alone(tg, world)
        real, tries = rig.listener.updates, []

        async def updates(offset, timeout, limit=100):
            if limit == 1 and offset == ident + 1:
                tries.append(1)
                if how == "no line":
                    raise NetworkError("down")
                if len(tries) == 1:
                    tg.swallow("getupdates")            # Telegram confirms, and the answer is lost
            return await real(offset, timeout, limit)

        rig.listener.updates = updates
        ident = tg.next
        tg.tap("xf:mercy:mark")
        await until(lambda: any("not certain" in t for t in tg.texts()))
        await asyncio.sleep(0.3)
        assert rig.done == [] and [t for t in tg.texts() if "not certain" in t] == [
            "It is not certain that this was done: Take a PC off the list. Look, and send it again if not."]
        assert rig.book.doubtful() == [] and rig.book.known(ident)

    run(test)


def test_rule_3_a_409_that_nobody_claims_is_foreign_and_five_of_them_are_told_once(world):
    async def test(tg):
        rig = await alone(tg, world)
        async with Bot(TOKEN, base_url=f"{tg.url}/bot") as other:
            for _ in range(5):
                await until(lambda: rig.listening and tg.listeners, what="listens again")
                tg.calm = 0
                try:
                    await other.get_updates(timeout=1, read_timeout=2)
                except TelegramError:
                    pass
        await until(lambda: rig.listener.status == "foreign")
        await until(lambda: any("Another program uses the bot of laptop" in t for t in tg.texts()) and rig.listening)
        assert sum("Another program" in t for t in tg.texts()) == 1
        assert json.loads(rig.alive.read_text())["state"] == "foreign"

    run(test)


def test_rule_3_a_pc_that_had_the_chat_just_before_does_not_answer_for_a_stranger(world):
    """Else every PC would stand by while another program empties the queue."""
    async def test(tg):
        seed(tg, pcs(entry("laptop"), entry("mercy", since=2_000_000_000, listened=int(time.time()) - 4)))      # "just": seconds
        rig = Rig(tg, pcs(entry("laptop")), world).start()
        tg.say("here")
        await until(lambda: rig.listening)
        await until(lambda: tg.listeners)
        async with Bot(TOKEN, base_url=f"{tg.url}/bot") as other:
            tg.calm = 0
            try:
                await other.get_updates(timeout=1, read_timeout=4)
            except TelegramError:
                pass
        await until(lambda: rig.listener.foreign, what="counted as a stranger")

    run(test)


@pytest.mark.parametrize("claim", ["list", "card", "a list read before it joined"])
def test_rule_3_a_409_that_one_of_the_bot_claims_is_no_stranger(world, claim):
    async def test(tg):
        said = []

        async def claims():
            return said

        rig = await alone(tg, world, claims=claims) if claim != "list" else None
        if claim == "list":
            seed(tg, two("girni"))
            rig = Rig(tg, two("girni"), world).start()
            tg.say("here")
            await until(lambda: rig.listening)
        later = int(await since(rig)) + 1       # the other one took the chat after this PC: an `l` from before gives it back after HOLD
        if claim == "card":
            said.append(later)
            seed(tg, pcs(entry("laptop"), entry("server", since=2_000_000_000)))
            tg.bad = {"setmycommands"}
        else:
            seed(tg, pcs(entry("girni", since=1), entry("laptop"), entry("mercy", since=2, listened=later), me=rig.name))
        async with Bot(TOKEN, base_url=f"{tg.url}/bot") as other:
            await until(lambda: tg.listeners)
            tg.calm = 0
            try:
                await other.get_updates(timeout=1, read_timeout=4)
            except TelegramError:
                pass
        await until(lambda: rig.listener.conflicted_at and not rig.listener.unclaimed, what="has judged the 409, HOLD after it came")
        await asyncio.sleep(HOLD)
        assert rig.listener.foreign == [] and not rig.listening, "the chat stays with the PC that took it"

    run(test)


def test_the_agent_hears_when_this_pc_began_to_listen(world):
    """For the `l` of its card: the other PCs claim a 409 by it when Telegram refuses the write of the list (rule 3)."""
    async def test(tg):
        said = []

        async def state(info):
            said.append(info)

        began = int(time.time())
        rig = await alone(tg, world, state=state)
        await until(lambda: any(info.get("l") for info in said), what="no moment in what the agent hears")
        assert began - 2 <= said[-1]["l"] <= time.time() + 1
        await rig.end()

    run(test)


def test_after_a_reload_with_another_owner_the_list_of_pcs_is_his(world, monkeypatch):
    async def test(tg):
        await alone(tg, world)
        await until(lambda: ("chat:1", "eo") in tg.commands)
        tg.started.add(2)
        monkeypatch.setattr(ui, "ALLOWED", {2})             # what SIGHUP does with ALLOWED_USER_IDS
        tg.tap("m:nobody00", user=2)                        # names no PC of the list, so the list is read anew
        await until(lambda: ("chat:2", "eo") in tg.commands, what="the list is still the old owner's")

    run(test)
