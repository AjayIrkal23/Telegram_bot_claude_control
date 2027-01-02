"""Where the turns of two PCs meet: a lock that both see, a chat given up at once, a foreign listener across a break. The real listener
against faketelegram (numbers made small)."""
import asyncio
import time

import pytest
from telegram import Bot
from telegram.error import NetworkError

import board
import listen_stand
import listener
from fakepcs import entry, pcs
from listenrig import ABSENT, BOARD, HOLD, LOOK, TOKEN, Rig, alone, both, looked, run, seed, since, two, until, world  # noqa: F401


def test_a_lock_seen_while_standing_by_leaves_the_pc_it_names_its_time(world):
    """Whoever looks locks itself at once. The button stays for the PC in it, also for one that looks a little later."""
    async def test(tg):
        told = []

        async def tell(entry, ident, panel):
            told.append(entry.name)
            return False                                                        # no peer link

        seed(tg, two("girni"))
        girni = Rig(tg, two("girni"), world, tell=tell).start()
        await until(lambda: girni.listener.board_read)
        tg.tap("vpc:lock:mercy")
        await until(lambda: girni.done == ["vpc:lock:mercy"])
        await asyncio.sleep(ABSENT / 2)
        mercy = Rig(tg, two("mercy"), world).start()
        await until(lambda: mercy.done == ["vpc:lock:mercy"], ABSENT * 4, "mercy locks itself")
        assert girni.done == ["vpc:lock:mercy"] and told == ["mercy"]

    run(test)


def test_a_lock_button_of_a_pc_that_joined_a_moment_ago_is_handed_to_it(world):
    async def test(tg):
        rig = await alone(tg, world)
        seed(tg, pcs(entry("laptop"), entry("mercy", since=2_000_000_000)))      # the list in the memory does not name it yet
        tg.tap("vpc:lock:mercy")
        await until(lambda: rig.done == ["vpc:lock:mercy"] and not rig.listening, what="hands it over")
        assert tg.pending() == 1

    run(test)


def test_a_pc_that_gives_the_chat_up_at_once_still_says_when_it_had_it(world):
    """Else the PC that it took the chat from counts it as a foreign program (rule 3)."""
    async def test(tg):
        girni, mercy = await both(tg, world)
        tg.tap("x:girni:key")
        await until(lambda: girni.listening)
        tg.tap("x:mercy:key")
        await until(lambda: mercy.listening)
        gave_up = time.time()

        def moment():
            return next((e.listened for e in board.entries(tg.commands[BOARD]) if e.name == "girni"), 0)

        await until(moment, 8, "girni's moment")
        assert moment() <= gave_up, "when it began to listen, not when this was written: else it looks newer than its successor"

    run(test)


def three(me: str):
    return pcs(entry("girni", since=1), entry("mercy", since=2), entry("studio", since=3), me=me)


def looks(tg) -> int:
    """getUpdates calls that only look: the ones of a PC that stands by."""
    return sum(method == "getupdates" and str(args.get("limit")) == "1" for _, method, args in tg.asked)


@pytest.mark.parametrize("woken", [False, True])
def test_with_three_pcs_a_single_answer_with_something_pending_is_not_looked_at(world, woken):
    """It may be the listener's own moment, and a look would end its long poll (rule 1). After a word of a peer one answer is enough."""
    async def test(tg):
        seed(tg, three("girni"))
        rig = Rig(tg, three("studio"), world).start()
        await until(lambda: rig.listener.board_read)
        await looked(tg, 1)
        tg.say("x")
        if woken:
            rig.wake.set()
        await looked(tg, 1)
        await asyncio.sleep(LOOK / 3)
        assert looks(tg) == (1 if woken else 0)
        await looked(tg, 1)
        await until(lambda: looks(tg) >= 1)
        await rig.end()

    run(test)


def test_rule_1_counts_anew_after_a_hand_over(world):
    """What was pending before this PC listened is no first answer: right after it has given the chat up, the PC that takes it needs
    its moment to confirm."""
    async def test(tg):
        seed(tg, three("girni"))
        rig = Rig(tg, three("studio"), world).start()
        await until(lambda: rig.listener.board_read)
        tg.say("here")
        await until(lambda: rig.listening and rig.done == ["here"])
        ident = tg.next
        tg.tap("x:girni:key")

        def between():
            """The answers with something pending from the hand-over to the first look; None while there is no look."""
            calls = [(method, args) for _, method, args in tg.asked]
            one = [m == "getupdates" and str(a.get("limit")) == "1" for m, a in calls]          # a confirming or a look
            gave = next((i for i, (_, a) in enumerate(calls) if one[i] and str(a.get("offset")) == str(ident)), None)
            after = calls[gave + 1:] if gave is not None else []
            look = next((i for i, (m, a) in enumerate(after) if m == "getupdates" and str(a.get("limit")) == "1"), None)
            return None if look is None else sum(m == "getwebhookinfo" for m, _ in after[:look])

        await until(lambda: between() is not None)
        assert between() == 2
        await rig.end()

    run(test)


def test_the_second_answer_of_rule_1_is_asked_soon(world, monkeypatch):
    """Else every request for a PC that stands by waits one whole LOOK longer."""
    monkeypatch.setattr(listener, "LOOK", 3)
    monkeypatch.setattr(listen_stand, "SOON", 0.1)

    async def test(tg):
        seed(tg, three("girni"))
        rig = Rig(tg, three("studio"), world).start()
        await until(lambda: rig.listener.board_read)
        await looked(tg, 1)
        tg.say("x")
        await looked(tg, 1)                     # the first answer with something pending
        assert looks(tg) == 0
        await until(lambda: looks(tg) >= 1, 1.5, "the second answer")
        await rig.end()

    run(test)


@pytest.mark.parametrize("taken", [False, True])
def test_a_pc_that_handed_over_listens_again_unless_one_of_the_list_took_the_chat(world, monkeypatch, taken):
    """Somebody always listens (rule 2). Else what a foreign program takes between two PCs is never noticed."""
    monkeypatch.setattr(listen_stand, "RETAKE", 0.5)

    async def test(tg):
        seed(tg, two("girni"))
        girni = Rig(tg, two("girni"), world).start()
        tg.say("here")
        await until(lambda: girni.listening and girni.done == ["here"])
        tg.tap("x:mercy:1")
        await until(lambda: not girni.listening)
        tg.queue.clear()                        # it is taken by somebody, and mercy is not running here
        if taken:
            seed(tg, pcs(entry("girni", since=1), entry("mercy", since=2, listened=int(time.time())), me="girni"))
            await asyncio.sleep(1.5)
            assert not girni.listening
        else:
            await until(lambda: girni.listening, 4)
        await girni.end()

    run(test)


def test_a_refusal_that_waited_for_the_line_is_shown_after_a_crash(world):
    """Telegram has the confirming, the answer is lost, the PC dies: without the book the tap is never answered."""
    async def test(tg):
        seed(tg, two("girni"))
        girni = Rig(tg, two("girni"), world).start()
        real, ident, down = girni.listener.updates, tg.next, []

        async def updates(offset, timeout, limit=100):
            if down:
                raise NetworkError("the line stays down")
            if offset == ident + 1:
                down.append(1)
                tg.swallow("getupdates")                # Telegram confirms, and the answer is lost
            return await real(offset, timeout, limit)

        girni.listener.updates = updates
        tg.tap("y:mercy:key:mark")
        await until(lambda: girni.listener.refusals and tg.pending() == 0)
        await girni.kill()
        assert girni.absent == []
        again = Rig(tg, two("girni"), world).start()
        await until(lambda: again.absent == [("y:mercy:key:mark", "mercy")])
        await again.end()
        third = Rig(tg, two("girni"), world).start()
        await asyncio.sleep(ABSENT)
        assert third.absent == [] and third.done == []

    run(test)


def test_a_break_does_not_end_foreign_and_what_is_owed_is_told_meanwhile(world):
    async def test(tg):
        rig = await alone(tg, world)
        listening = rig.listener
        listening.conflicted_at = listening.clock()
        for _ in range(5):
            await listening.count_foreign()
        rig.book.begin(7, "Stop a session", 1)
        listening.broken = rig.book.broken()
        await until(lambda: any("stopped in the middle" in text for text in tg.texts()), 3, "told while foreign")
        await listening.failed(NetworkError("down"))                             # one break of the line
        listening.good()
        assert listening.status == "foreign"
        listening.conflicted_at -= 600                                           # ten quiet minutes
        listening.calm()
        assert listening.status == "ok" and not listening.insist                 # else it takes the chat back for ever

    run(test)


@pytest.mark.parametrize("reading", [0, 2])
def test_a_409_that_only_the_whole_seconds_give_to_another_pc_leaves_the_chat_to_somebody(world, reading):
    """The other one had the chat a moment before this one took it: its `l` claims a 409 that a foreign program made, and both would stand
    by while that program empties the queue (rule 3). The seconds that reading the list takes do not make this PC's begin earlier."""
    async def test(tg):
        seed(tg, two("girni"))
        girni = Rig(tg, two("girni"), world).start()
        tg.say("here")
        await until(lambda: girni.listening and girni.done == ["here"])
        before = entry("mercy", since=2, listened=int(await since(girni)) - 1)
        seed(tg, pcs(entry("girni", since=1), before, me="girni"))
        refresh, slow = girni.pcs.refresh, [reading]

        async def read(*args, **more):
            await asyncio.sleep(slow.pop() if slow else 0)
            return await refresh(*args, **more)

        girni.pcs.refresh = read
        stranger =asyncio.ensure_future(Bot(TOKEN, base_url=f"{tg.url}/bot").get_updates(timeout=1))
        await until(lambda: not girni.listening)
        await until(lambda: girni.listening, HOLD * 6, "this PC takes the chat back")
        await asyncio.gather(stranger, return_exceptions=True)      # it may get the 409 of this PC's coming back
        await girni.end()

    run(test)
