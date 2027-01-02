"""Which root terminals the sweep may end, and when: never one that he looks at, has just left, or in which something
runs."""

import asyncio

import pytest

from vpc.common.protocol import VpcError
from vpc.root.verbs import terminals, termview
from vpc.tests.data.root_verbs.terminals import SIZE, View, attached, new, shows, text, types, world  # noqa: F401
from vpc.tests.fixtures.rootlab import browser, lab, refused, scenario, telegram  # noqa: F401
from vpc.tests.fixtures.rootparts import Wire


async def there(it) -> list[str]:
    return [row["id"] for row in await it.op("read", what="terms")]


@pytest.mark.parametrize("line, command", [("exec sleep 300", "sleep"), ("sleep 300 & echo $((6*7))", "bash")])
@scenario
async def test_what_runs_and_prints_nothing_is_no_idle_shell(world, tmp_path, line, command):
    """In the place of the shell it is alone, as an idle shell is; behind the shell nobody sees it."""
    async with world() as it:
        term = await new(it, tmp_path)
        await shows(it, term, "$")
        await types(it, term, line)
        if command == "bash":
            await shows(it, term, "\n42")
        for _ in range(80):
            if (await it.op("read", what="terms"))[0]["command"] == command:
                break
            await asyncio.sleep(0.1)
        it.pass_time(1900)
        await termview.sweep(it.core)
        assert await there(it) == [term]


@scenario
async def test_one_that_he_opens_while_another_is_being_closed_stays(world, tmp_path, monkeypatch):
    """Closing one can take ten seconds. What the sweep saw before that is no reason to end the next one."""
    async with world() as it, Wire(it) as wire:
        for _ in range(2):
            await shows(it, await new(it, tmp_path, title="build"), "$")
        first, second = await there(it)
        it.pass_time(1900)
        phone, begun, go = await it.ready(), asyncio.Event(), asyncio.Event()

        async def slow(argv, *more, **given):
            begun.set()
            await go.wait()
            return 0, "", ""

        monkeypatch.setattr(it.core, "run", slow)
        sweeping = asyncio.ensure_future(termview.sweep(it.core))
        await begun.wait()
        view = await attached(it, phone, second, wire)
        await view.until(lambda: b"$ " in view.out)
        go.set()
        await sweeping
        assert await there(it) == [second]


@scenario
async def test_half_an_hour_begins_when_he_stops_looking(world, tmp_path):
    """He reads for an hour, and then the phone's screen goes dark for a minute."""
    async with world() as it, Wire(it) as wire:
        phone, term = await it.ready(), await new(it, tmp_path, title="build")
        view = await attached(it, phone, term, wire)
        await view.until(lambda: view.said and b"$ " in view.out)
        await asyncio.sleep(0.3)
        it.pass_time(3600)
        await termview.sweep(it.core)
        wire.writer.close()
        for _ in range(50):
            if not (await it.op("read", what="terms"))[0]["viewers"]:
                break
            await asyncio.sleep(0.1)
        it.pass_time(60)
        await termview.sweep(it.core)
        assert await there(it) == [term]
        it.pass_time(1800)
        await termview.sweep(it.core)
        assert await there(it) == []


@scenario
async def test_a_new_start_of_vpc_root_leaves_him_time_to_come_back(world, tmp_path, monkeypatch):
    """It cuts every view, and he has to unlock before he can look again."""
    async with world() as it:
        await shows(it, await new(it, tmp_path), "$")
        it.pass_time(1900)
        monkeypatch.setattr(termview, "SWEEP", 0.3)
        await it.again()
        await asyncio.sleep(0.8)
        assert len(await there(it)) == 1
        for _ in range(60):
            if not await there(it):
                return
            await asyncio.sleep(0.1)
        raise AssertionError("the idle shell was never ended")


@scenario
async def test_what_stays_wrong_is_told_once(world, tmp_path, monkeypatch):
    """The server has died and left its socket: that is no line in the journal every minute, for weeks."""
    monkeypatch.setattr(termview, "SWEEP", 0.02)
    async with world() as it:
        await new(it, tmp_path)
        wrong, rounds, told = [], [], []

        async def tmux(core, *args, **more):
            rounds.append(args)
            if wrong[-1]:
                raise VpcError("failed", wrong[-1])
            return "1"

        async def five_rounds():
            begun = len(rounds)
            await it.settle(lambda: len(rounds) > begun + 5)

        monkeypatch.setattr(it.core, "broke", lambda error: told.append(error.msg))
        for error in ("no server running", "server exited", "", "server exited"):
            wrong.append(error)
            monkeypatch.setattr(terminals, "tmux", tmux)
            await five_rounds()
        assert told == ["no server running", "server exited", "server exited"]
