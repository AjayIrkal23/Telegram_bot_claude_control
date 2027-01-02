"""The real listener in simulated time, with the numbers of contracts 26.2: 2,000 requests in each world, a fixed seed (8 of them in the calm
worlds). No request that names a PC is done twice or elsewhere, and every request is done, refused with a page, or told to him by name (tests.md 1.1)."""
import asyncio
import logging
import random
from types import SimpleNamespace

import pytest

import board
import ui
import views
from listensim import in_world, now, simulate
from vpc.common import pcs as common

CALM, ROUGH, THIEF, SHORT = "calm", "rough", "thief", "thief that leaves"
WORLDS = {
    "2 PCs": (CALM, 2, {}),
    "2 PCs that reach each other": (CALM, 2, {"link": True}),
    "3 PCs": (CALM, 3, {}),
    "5 PCs": (CALM, 5, {}),
    "an installer that waits": (CALM, 2, {"setup": True}),
    "2 PCs, crashes and lost lines": (ROUGH, 2, {"rough": True}),
    "3 PCs, crashes and lost lines": (ROUGH, 3, {"rough": True}),
    "3 PCs that reach each other, crashes and lost lines": (ROUGH, 3, {"rough": True, "link": True}),
    "2 PCs, both off for ten minutes": (ROUGH, 2, {"nights": True}),
    "2 PCs and a foreign listener for 200 s": (SHORT, 2, {"thief": 200}),
    "2 PCs and a foreign program that polls all the time": (THIEF, 2, {"thief": 10**9}),
}


@pytest.fixture(autouse=True)
def world(monkeypatch):
    monkeypatch.setattr(ui, "ALLOWED", {1})
    monkeypatch.delenv("PCS", raising=False)
    monkeypatch.setattr(board, "_date", None)
    logger = logging.getLogger("claude-rc-bot")
    monkeypatch.setattr(logger, "disabled", True)


def test_a_lone_pc_with_an_installer_waiting_asks_little_and_serves_the_tap_behind_it(monkeypatch):
    async def scenario(world):
        world.pcs[0].start()
        await asyncio.sleep(120)
        began, setup = now(), world.tg.say("/start setup-abc")
        await asyncio.sleep(2)
        at, tap = now(), world.tg.tap(f"x:{views.tag('girni')}:1")
        await asyncio.sleep(60)
        calls = sum(began <= moment < began + 60 for moment, *_ in world.tg.asked)
        return calls, len(world.done[setup]), [t - at for t, _ in world.done[tap]], world.tg.pending()

    calls, setups, taps, waiting = in_world(monkeypatch, 7, 1, scenario)
    assert calls <= 20, calls
    assert setups == 1 and len(taps) == 1 and taps[0] <= 15 and waiting == 0, (setups, taps, waiting)


LIST = frozenset({"getmycommands", "setmycommands"})       # what Telegram answers with 400 while it refuses the list
BLIND = "cannot read the list of your PCs"


def named(world, pc) -> None:
    pc.listener.pcs.names = ",".join(p.name for p in world.pcs)     # what stands in while the list is refused


async def started(world, monkeypatch) -> None:
    monkeypatch.setattr(common, "peers", lambda: ())        # never the joined PCs of the machine that runs the test
    monkeypatch.setattr(common, "others", lambda: ())
    for pc in world.pcs:
        pc.start()
        named(world, pc)
        await asyncio.sleep(2)
    await asyncio.sleep(60)


def told(world) -> list[str]:
    """Which PC has said that it cannot read the list: one name for each message that is in the chat."""
    return [text.split()[0] for text in world.tg.texts() if BLIND in text]


def refused_list(monkeypatch, seed: int, count: int) -> SimpleNamespace:
    """Telegram refuses the list for ten minutes, no PC reaches another, and one request in the middle is for a PC that does not listen.
    `moved`: who began to listen from the refusal on, until long after the list is back. `asked`: each request with its PC."""
    async def scenario(world):
        moved, asked = [], []
        await started(world, monkeypatch)
        for pc in world.pcs:
            async def noted(name=pc.name, begin=pc.listener.begin):
                moved.append(name)
                await begin()

            pc.listener.begin = noted
        first, = (p for p in world.pcs if p.listener.listening)
        other = next(p for p in world.pcs if p is not first)

        async def word(minutes: int) -> None:
            for _ in range(minutes):
                asked.append((world.tg.say(f"w{len(asked)}"), None))
                await asyncio.sleep(random.uniform(50, 70))

        def tap() -> None:
            asked.append((world.tg.tap(f"x:{views.tag(other.name)}:{len(asked)}"), other.name))

        world.tg.bad = set(LIST)
        await word(3)
        tap()                                                # the one hand-over
        await asyncio.sleep(20)
        await word(7)
        world.tg.bad = set()
        await word(15)                                      # long enough for every PC to read and write the list again
        by_itself = list(moved)
        tap()
        await asyncio.sleep(60)
        done = [(target, [pc for _, pc in world.done[ident]]) for ident, target in asked]
        foreign = any("Another program uses the bot" in text for text in world.tg.texts())
        return SimpleNamespace(moved=by_itself, other=other.name, asked=done, foreign=foreign, told=told(world))

    return in_world(monkeypatch, seed, count, scenario)


@pytest.mark.parametrize("count, seed", [(2, 7), (2, 75), (3, 7), (3, 87)])
def test_a_refused_list_without_a_link_does_not_send_the_chat_to_and_fro(monkeypatch, count, seed):
    """Rules 2 and 3 ask for `l` of the list; while Telegram refuses it, no PC sees another's. Seed 87 has a stray 409 of three PCs,
    seed 75 a word that was drawn twice when the chat was taken back after the list had come back."""
    got = refused_list(monkeypatch, seed, count)
    wrong = [(target, pcs) for target, pcs in got.asked if len(pcs) != 1 or (target and pcs != [target])]
    assert not wrong, wrong                                  # none lost, none done twice, none on another PC
    # the hand-over; with two PCs nothing by itself, with three once at most
    assert got.moved[:1] == [got.other] and len(got.moved) <= (1 if count == 2 else 2), got.moved
    assert not got.foreign
    assert got.told and len(got.told) == len(set(got.told)), got.told       # without a stranger too, once from a PC at most


def half_an_hour(monkeypatch, seed: int, count: int, holder: int, writes: str, thief: bool, link: bool = False) -> SimpleNamespace:
    """The list is refused, and he writes once a minute, words or taps for one PC after the other. `holder`: the place in the order of the PC
    that has the chat at the start. `after`: seconds from the start of a program with his token until the first message about it."""
    async def scenario(world):
        await started(world, monkeypatch)
        world.tg.bad = set(LIST)
        names = sorted(p.name for p in world.pcs)
        asked = [(world.tg.tap(f"x:{views.tag(names[holder])}:0"), names[holder])]
        await asyncio.sleep(30)                             # no PC has had a reason to read the list again
        program = asyncio.ensure_future(world.thief(10**9, after=0)) if thief else None
        began = now()
        for n in range(1, 31):
            target = names[n % count] if writes == "taps" else None
            asked.append((world.tg.tap(f"x:{views.tag(target)}:{n}") if target else world.tg.say(f"w{n}"), target))
            await asyncio.sleep(60)
        if program:
            program.cancel()
        after = next((at - began for at, method, args in world.tg.asked
                      if method == "sendmessage" and (BLIND in args["text"] or "Another program uses the bot" in args["text"])), None)
        done = [(target, [pc for _, pc in world.done[ident]]) for ident, target in asked]
        return SimpleNamespace(after=after, told=told(world), asked=done)

    return in_world(monkeypatch, seed, count, scenario, link)


SILENT = [(1, "words"), (0, "taps"), (1, "taps")]       # the worlds without any word about a stranger's program


@pytest.mark.parametrize("holder, writes", SILENT)
@pytest.mark.parametrize("count", [2, 3])
def test_a_pc_that_cannot_know_who_has_the_chat_tells_him_within_8_minutes(monkeypatch, count, holder, writes):
    got = half_an_hour(monkeypatch, 7, count, holder, writes, thief=True)
    assert got.after is not None and got.after <= 8 * 60, got.after
    assert got.told and len(got.told) == len(set(got.told)), got.told
    assert all(len(pcs) <= 1 and set(pcs) <= {target or pcs[0]} for target, pcs in got.asked if pcs), got.asked


@pytest.mark.parametrize("holder, writes", SILENT)
@pytest.mark.parametrize("count", [2, 3])
def test_without_such_a_program_each_pc_says_it_once_at_most_and_nothing_is_lost(monkeypatch, count, holder, writes):
    got = half_an_hour(monkeypatch, 7, count, holder, writes, thief=False)
    assert len(got.told) == len(set(got.told)), got.told
    wrong = [(target, pcs) for target, pcs in got.asked if len(pcs) != 1 or (target and pcs != [target])]
    assert not wrong, wrong


@pytest.mark.parametrize("holder, writes", SILENT)
def test_with_a_peer_link_nothing_is_said_about_the_list(monkeypatch, holder, writes):
    got = half_an_hour(monkeypatch, 7, 2, holder, writes, thief=True, link=True)
    assert got.told == [], got.told


def test_it_is_said_once_for_each_time_without_the_list_also_after_a_restart_and_a_failed_send(monkeypatch):
    async def scenario(world):
        await started(world, monkeypatch)
        first, other = sorted(world.pcs, key=lambda p: not p.listener.listening)
        world.tg.bad = LIST | {"sendmessage"}
        world.tg.tap(f"x:{views.tag(other.name)}:1")        # the one that had the chat stands by from here on
        await asyncio.sleep(600)
        seen = [told(world)]
        world.tg.bad = set(LIST)
        await asyncio.sleep(10)                             # tried again with the next tick
        seen.append(told(world))
        first.crash()
        first.start()
        named(world, first)
        await asyncio.sleep(900)
        seen.append(told(world))
        world.tg.bad = set()
        await asyncio.sleep(700)                            # the list is read every minute: that time is over
        world.tg.bad = set(LIST)
        await asyncio.sleep(1200)
        seen.append(told(world))
        return first.name, seen

    name, seen = in_world(monkeypatch, 7, 2, scenario)
    assert seen == [[], [name], [name], [name, name]], seen


@pytest.mark.parametrize("name", WORLDS)
def test_each_request_is_done_once_on_its_pc_and_none_is_lost(monkeypatch, name):
    kind, count, how = WORLDS[name]
    waits = []
    for seed in range(7, 15) if kind == CALM else (7,):    # with 5 PCs half of the seeds are above 6 s: no single one decides
        got = simulate(monkeypatch, seed, count, 2000, **how)
        print(f"{name}, seed {seed}: wait {got.most:.1f} s (95 %), {got.longest:.0f} s (longest); refused {got.refused}; "
              f"drawn by two PCs {got.twice}; two pages for one tap {got.both}; gone {len(got.gone)}")
        assert got.wrong == [], got.wrong[:3]
        assert got.gone == [], (len(got.gone), got.gone[:5])
        if kind == CALM:
            assert got.longest <= 30 and got.refused == 0
            waits += got.waits
        elif kind == ROUGH:
            assert got.most <= 120
        elif kind == SHORT:     # 200 s bring the fifth 409 in about two worlds of three (seeds 1-150): counted always, told with the fifth
            assert got.counted and got.foreign == (got.counted >= 5), got.counted
        else:
            assert got.foreign
    if waits:
        most = sorted(waits)[int(len(waits) * .95)]
        print(f"{name}: wait {most:.2f} s (95 %) over 8 seeds")
        assert most <= (7 if count > 3 else 6), most
