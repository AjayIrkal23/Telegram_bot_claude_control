"""A PC that was taken off the list takes no turn at the bot until a setup has joined it again (contracts 27.8), in the simulator."""
import asyncio
import random
from dataclasses import replace

import pytest

import board
import views
from listensim import EPOCH, in_world, now
from test_listen_sim import LIST, named, started, told, world  # noqa: F401 - `world` is the fixture of these worlds


def off_and_on(world, pc) -> None:
    pc.crash()
    pc.start()
    named(world, pc)


@pytest.mark.parametrize("listens", [True, False])
@pytest.mark.parametrize("count", [2, 3])
def test_a_pc_that_was_taken_off_takes_no_turn_until_it_has_joined_again(monkeypatch, count, listens):
    async def scenario(world):
        await started(world, monkeypatch)
        chat, = (p for p in world.pcs if p.listener.listening)
        gone = chat if listens else next(p for p in world.pcs if p is not chat)
        stays = [p for p in world.pcs if p is not gone]
        asked = []

        async def words(count: int) -> None:
            for _ in range(count):
                asked.append(world.tg.say(f"w{len(asked)}"))
                await asyncio.sleep(random.uniform(50, 70))

        await words(2)
        assert await board.forget(stays[0].listener.app.bot, 1, gone.entry.id)
        removed = now()
        await words(3)
        late = asked[-1:]                       # asked more than a minute after the mark: none of these may be its
        await asyncio.sleep(70)                 # every PC reads the list, and the mark, each minute
        world.tg.commands.clear()               # the list comes back empty, and the next looks of all read that
        await asyncio.sleep(700)
        await words(2)
        world.tg.bad = set(LIST)
        await asyncio.sleep(700)
        off_and_on(world, gone)                 # a restart while the list is refused
        await words(2)
        world.tg.bad = set()
        await asyncio.sleep(700)
        off_and_on(world, gone)                 # and one while it is read again, without the mark
        for pc in stays:
            pc.crash()
        await words(3)                          # nobody else is on: what waits still is not its
        alone = asked[-3:]
        for pc in stays:
            pc.start()
            named(world, pc)
        await asyncio.sleep(120)
        turns = [at for at in gone.turns if at > removed]
        theirs = [ident for ident in [*late, *alone] if any(name == gone.name for _, name in world.done[ident])]

        gone.entry = replace(gone.entry, since=int(EPOCH + now()))      # joined again: a new setup, and the bot starts anew
        off_and_on(world, gone)
        await asyncio.sleep(60)
        tap = world.tg.tap(f"x:{views.tag(gone.name)}:1")
        await asyncio.sleep(60)
        done = {len(world.done[ident]) for ident in late}
        return turns, theirs, done, gone.listener.pcs.off, [name for _, name in world.done[tap]], gone.name, told(world)

    turns, theirs, done, off, tap, name, said = in_world(monkeypatch, 7, count, scenario)
    assert turns == [] and theirs == [], (turns, theirs)
    assert done == {1}, done                    # what came while others were there was done by one of them
    assert not off and tap == [name], (off, tap)
    assert name not in said, said               # taken off, it has nothing to say about a list that it cannot read


async def listener_and_rest(world, monkeypatch) -> tuple:
    await started(world, monkeypatch)
    gone, *stays = sorted(world.pcs, key=lambda p: not p.listener.listening)
    return gone, stays


async def take_off(world, gone, stays) -> None:
    assert await board.forget(stays[0].listener.app.bot, 1, gone.entry.id)


@pytest.mark.parametrize("count", [2, 3])       # with three no other PC is alone and takes the chat: it has to give it up by itself
def test_a_listener_that_was_taken_off_gives_the_chat_up_also_when_nothing_comes(monkeypatch, count):
    async def scenario(world):
        gone, stays = await listener_and_rest(world, monkeypatch)
        await take_off(world, gone, stays)
        await asyncio.sleep(130)                # a minute until it reads the mark, and the long poll that it is in
        return gone.listener.listening, gone.listener.pcs.off

    assert in_world(monkeypatch, 7, count, scenario) == (False, True)


def test_a_listener_that_knows_its_mark_takes_nothing_more(monkeypatch):
    async def scenario(world):
        gone, stays = await listener_and_rest(world, monkeypatch)
        await take_off(world, gone, stays)
        for _ in range(200):
            if gone.listener.pcs.off:
                break
            await asyncio.sleep(1)
        assert gone.listener.pcs.off and gone.listener.listening       # still in its long poll: what comes now comes to it
        word = world.tg.say("w0")
        await asyncio.sleep(130)
        return [name for _, name in world.done[word]], gone.name

    done, name = in_world(monkeypatch, 7, 3, scenario)
    assert len(done) == 1 and name not in done, done


def test_what_it_was_at_when_it_learnt_of_its_mark_is_not_done_again(monkeypatch):
    async def scenario(world):
        gone, _ = await listener_and_rest(world, monkeypatch)
        take = gone.listener.take

        async def at_this_one(update):          # the read that shows the mark ends while it is at a request
            done = await take(update)
            gone.listener.pcs.off = True
            return done

        gone.listener.take = at_this_one
        word = world.tg.say("w0")
        await asyncio.sleep(200)
        return len(world.done[word]), gone.listener.listening

    assert in_world(monkeypatch, 7, 3, scenario) == (1, False)


def test_one_that_stands_by_and_knows_its_mark_does_not_take_what_waits_for_another(monkeypatch):
    async def scenario(world):
        _, (gone, other) = await listener_and_rest(world, monkeypatch)
        await take_off(world, gone, [p for p in world.pcs if p is not gone])
        await asyncio.sleep(70)
        assert gone.listener.pcs.off
        for pc in world.pcs:
            if pc is not gone:
                pc.crash()
        tap = world.tg.tap(f"x:{views.tag(other.name)}:1")     # its PC is off: one that stands by would answer in its place
        await asyncio.sleep(120)
        return world.refused[tap], world.tg.pending()

    assert in_world(monkeypatch, 7, 3, scenario) == ([], 1)


def test_a_pc_whose_line_was_down_does_not_take_the_chat_back_after_it_was_taken_off(monkeypatch):
    async def scenario(world):
        await started(world, monkeypatch)
        gone, stays = sorted(world.pcs, key=lambda p: not p.listener.listening)
        gone.net = False
        await asyncio.sleep(90)                 # longer than its long poll: it gives the chat up, and would take it back with the line
        assert not gone.listener.listening
        assert await board.forget(stays.listener.app.bot, 1, gone.entry.id)
        removed = now()
        gone.net = True
        await asyncio.sleep(120)
        return [at for at in gone.turns if at > removed], gone.listener.pcs.off

    assert in_world(monkeypatch, 7, 2, scenario) == ([], True)


@pytest.mark.parametrize("count", [2, 3])
def test_a_pc_that_has_not_seen_its_mark_yet_reads_the_list_before_its_turn(monkeypatch, count):
    async def scenario(world):
        await started(world, monkeypatch)
        gone = next(p for p in world.pcs if not p.listener.listening)
        stays = [p for p in world.pcs if p is not gone]
        assert await board.forget(stays[0].listener.app.bot, 1, gone.entry.id)
        removed = now()
        for pc in stays:
            pc.crash()                          # at once: what comes now only the one that was taken off sees
        word = world.tg.say("w0")
        await asyncio.sleep(120)
        return [at for at in gone.turns if at > removed], world.done[word], gone.listener.pcs.off, world.tg.pending()

    assert in_world(monkeypatch, 7, count, scenario) == ([], [], True, 1)


def test_a_single_pc_that_was_never_on_a_list_goes_on_listening(monkeypatch):
    async def scenario(world):
        await started(world, monkeypatch)
        pc, = world.pcs
        asked = []
        for bad, forget in ((set(), False), (set(LIST), False), (set(), True)):
            world.tg.bad = bad
            if forget:
                world.tg.commands.clear()
            await asyncio.sleep(700)
            off_and_on(world, pc)
            await asyncio.sleep(30)
            asked.append(world.tg.say(f"w{len(asked)}"))
            await asyncio.sleep(30)
        return pc.listener.listening, pc.listener.pcs.off, [len(world.done[ident]) for ident in asked]

    assert in_world(monkeypatch, 7, 1, scenario) == (True, False, [1, 1, 1])
