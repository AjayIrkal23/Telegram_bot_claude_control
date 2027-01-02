"""A full disk is told once (contracts 19.6), so its message waits for somebody who takes it; and what no chat waits for
gets its time, so that it does not come twice."""

import asyncio
import time

import pytest

from vpc.root.push import pusher
from vpc.tests.data.push.world import hand_in, subscribed, world
from vpc.tests.fixtures.rootlab import browser, lab, scenario, telegram  # noqa: F401
from vpc.tests.test_push_slow_line import slowly


@pytest.fixture(autouse=True)
def quick(monkeypatch):
    monkeypatch.setattr(pusher, "POLL", 0.01)


async def step(it, seconds: float) -> None:
    it.pass_time(seconds)
    await asyncio.sleep(0.08)


def disk(it):
    return it.core.push.tell("disk", "The disk / is nearly full: 9 GB of 466 free.", "overview", "disk:/")


def tags(service) -> list[str]:
    return [one["tag"] for one in service.shown()]


@pytest.mark.parametrize("status", [404, 410])
@scenario
async def test_a_full_disk_waits_for_the_next_subscription_when_the_only_one_is_dead(lab, status):
    async with world(lab) as (it, service):
        phone = await subscribed(it, service)
        service.answer(status)
        assert await disk(it) is False
        await step(it, 400)
        assert service.seen == [status]
        await hand_in(phone.who, service.subscribe(phone.key))
        await it.settle(lambda: service.kept)
        await step(it, 4000)
        assert tags(service) == ["mercy:disk:/"] and it.core.push._waiting == {}


@scenario
async def test_also_one_that_died_before_the_disk_was_looked_at(lab):
    """vpc-root has dropped it, and the agent has not yet heard that nobody wants to know."""
    async with world(lab) as (it, service):
        phone = await subscribed(it, service)
        service.answer(410)
        await it.core.push.tell("job", "x", "activity", "job:1")
        assert await disk(it) is False and service.seen == [410]
        await hand_in(phone.who, service.subscribe(phone.key))
        await it.settle(lambda: service.kept)
        await step(it, 100)
        assert tags(service) == ["mercy:disk:/"]  # the job is old news


@scenario
async def test_after_three_tries_a_full_disk_is_tried_every_hour_for_a_day(lab):
    async with world(lab) as (it, service):
        await subscribed(it, service)
        service.answer(*[500] * 4)
        assert await disk(it) is False
        for wait in (16, 61, 301):
            await step(it, wait)
        assert service.seen == [500] * 4
        await step(it, 3000)
        assert len(service.seen) == 4
        await step(it, 601)
        assert tags(service) == ["mercy:disk:/"]
        service.answer(*[500] * 40)
        service.seen.clear()
        assert await disk(it) is False
        for wait in (16, 61, 301, *[3601] * 30):
            await step(it, wait)
        assert len(service.seen) == 1 + 3 + 24 and it.core.push._waiting == {}


@scenario
async def test_it_waits_neither_past_the_lock_nor_for_who_switched_disks_off(lab):
    async with world(lab) as (it, service):
        phone = await subscribed(it, service)
        service.answer(410)
        await disk(it)
        await phone.who.act("vpc.lock_all")
        await phone.who.unlock()
        await hand_in(phone.who, service.subscribe(phone.key))
        await step(it, 4000)
        assert service.kept == [] and it.core.push._waiting == {}
        await phone.who.unlock()
        service.answer(410)
        await disk(it)
        await hand_in(phone.who, service.subscribe(phone.key), ["access"])
        await step(it, 4000)
        assert service.kept == [] and it.core.push._waiting == {}


@scenario
async def test_one_that_is_on_its_way_at_the_lock_is_not_kept_either(lab, monkeypatch):
    async with world(lab) as (it, service):
        phone = await subscribed(it, service)
        begun = slowly(monkeypatch, service, 0.3)
        telling = asyncio.ensure_future(disk(it))
        await it.settle(begun.is_set)
        it.core.lock_all()
        assert await telling is False and it.core.push._waiting == {}
        await phone.who.unlock()
        await hand_in(phone.who, service.subscribe(phone.key))
        await step(it, 4000)
        assert service.seen == []


@scenario
async def test_a_service_that_answers_late_gets_its_time_and_nothing_comes_twice(lab, monkeypatch):
    """What no chat waits for: the answer to vpc-root is due at once, the try goes on behind it."""
    async with world(lab) as (it, service):
        await subscribed(it, service)
        monkeypatch.setattr(pusher, "FIRST", 0.2)
        service.answer(201, seconds=0.6)
        began = time.monotonic()
        assert await it.core.push.tell("job", "x", "activity", "job:1") is False
        assert time.monotonic() - began < 0.5
        await it.settle(lambda: service.kept)
        await asyncio.sleep(0.1)
        await step(it, 16)
        assert service.seen == [201] and it.core.push._waiting == {}
