"""`bt`, `sound` and `drives` are sent "on change" (contracts 10.4): the PC looks as often as before and answers only
when what it reads is another thing."""
import asyncio
import types

import pytest
from vpc.agent.areas import devices
from vpc.agent.context import VpcError
from vpc.agent.devices import drives
from vpc.tests.data.net_dev.fakes import FakeCtx


@pytest.fixture
def onchange():
    from vpc.agent.devices import onchange
    return onchange


def source(values: list):
    """A reading that gives the next of `values`, the last one for ever."""
    async def read(ctx, args):
        value = values.pop(0) if len(values) > 1 else values[0]
        if isinstance(value, Exception):
            raise value
        return value
    return read


def test_the_first_reading_comes_at_once_and_the_next_only_with_a_change(onchange):
    async def go():
        fake, watch = FakeCtx(), onchange.on_change(source([1, 1, 1, 2]), 0.01)
        assert await asyncio.wait_for(watch(fake, {}), 0.5) == 1
        assert await asyncio.wait_for(watch(fake, {}), 0.5) == 2            # the two equal ones were not sent
    asyncio.run(go())


def test_it_answers_anyway_before_a_reading_takes_too_long(onchange, monkeypatch):
    monkeypatch.setattr(onchange, "STILL", 0.1)

    async def go():
        fake, watch = FakeCtx(), onchange.on_change(source([1]), 0.02)
        await watch(fake, {})
        assert await asyncio.wait_for(watch(fake, {}), 1) == 1
    asyncio.run(go())


def test_after_an_error_the_next_good_reading_is_told_at_once(onchange):
    async def go():
        fake, watch = FakeCtx(), onchange.on_change(source([1, VpcError("failed", "no"), 1]), 0.01)
        await watch(fake, {})
        with pytest.raises(VpcError):
            await asyncio.wait_for(watch(fake, {}), 0.5)
        assert await asyncio.wait_for(watch(fake, {}), 0.5) == 1            # the page's error goes away
    asyncio.run(go())


def test_one_reading_for_the_chat_never_waits(onchange):
    async def go():
        fake, watch = FakeCtx(), onchange.on_change(source([1]), 0.01)
        fake.app = types.SimpleNamespace(ctx=fake)
        for _ in range(2):
            assert await asyncio.wait_for(watch(fake, {}), 0.5) == 1
    asyncio.run(go())


@pytest.mark.parametrize("topic", ["bt", "sound", "drives"])
def test_the_three_topics_of_the_contract_are_on_change(topic):
    assert devices.TOPICS[topic].read.__module__ == "vpc.agent.devices.onchange"


def test_a_drive_list_that_stays_is_sent_once(monkeypatch):
    async def none():
        return {}
    monkeypatch.setattr(drives, "objects", none)

    async def go():
        fake, read = FakeCtx(), devices.TOPICS["drives"].read
        assert await asyncio.wait_for(read(fake, {}), 0.5) == {"rows": []}
        with pytest.raises(asyncio.TimeoutError):
            await asyncio.wait_for(read(fake, {}), 0.5)
    asyncio.run(go())
