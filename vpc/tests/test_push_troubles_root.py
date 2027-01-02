"""Sending on a bad day: a clock that was wrong, a disk that is full."""

import errno

from vpc.common.files.paths import explain
from vpc.root import store
from vpc.tests.data.push.world import heard, subscribed, world
from vpc.tests.fixtures.rootlab import browser, lab, scenario, telegram  # noqa: F401

HALF_DAY = 12 * 3600


@scenario
async def test_a_clock_that_is_set_right_brings_a_new_signature(lab):
    async with world(lab) as (it, service):
        await subscribed(it, service)
        real = it.core.clock.wall
        for step in (0, 13 * 3600, -86400):  # a PC comes up with a wrong clock, the time server sets it
            it.core.clock.wall = lambda step=step: real() + step
            assert await it.core.push.tell("access", "x") is True
            left = service.kept[-1]["claims"]["exp"] - (real() + step)
            assert 3600 < left <= HALF_DAY, step


@scenario
async def test_on_a_full_disk_one_dead_subscription_does_not_hide_that_a_phone_has_it(lab, monkeypatch):
    async with world(lab) as (it, service):
        first = await subscribed(it, service)
        second = await subscribed(it, service, "second")
        await heard(it, service)

        def full(*_):
            raise explain(OSError(errno.ENOSPC, "No space left on device"))

        monkeypatch.setattr(store, "write", full)
        service.answer(410, 201)
        assert await it.core.push.tell("job", "x", "activity", "job:1") is True
        kept = [it.core.push.subs.of(phone.id)["sub"] for phone in (first, second)]
        assert sorted(sub is None for sub in kept) == [False, True]
