"""What happens when a push service does not take a notification, and when it may make a sound (contracts 19.5)."""

import asyncio
import calendar
import time

import pytest

from vpc.root.push import message, pusher
from vpc.tests.data.push.world import ALL, hand_in, subscribed, world
from vpc.tests.fixtures.rootlab import browser, lab, refused, scenario, telegram  # noqa: F401


@pytest.fixture(autouse=True)
def quick(monkeypatch):
    monkeypatch.setattr(pusher, "POLL", 0.01)


# the signature


@scenario
async def test_one_signature_serves_eleven_hours_and_a_refused_one_is_made_anew(lab):
    async with world(lab) as (it, service):
        await subscribed(it, service)
        push = it.core.push

        async def signature() -> str:
            await push.tell("access", "x")
            return service.kept[-1]["headers"]["Authorization"] if service.seen[-1] == 201 else ""

        first = await signature()
        it.pass_time(10.9 * 3600)
        assert await signature() == first
        it.pass_time(0.2 * 3600)
        second = await signature()
        assert second != first
        service.answer(403)
        assert await signature() == ""
        assert await signature() not in ("", second)


# again


async def step(it, seconds: float) -> None:
    it.pass_time(seconds)
    await asyncio.sleep(0.08)


@scenario
async def test_what_stands_in_no_chat_is_tried_again_three_times(lab):
    async with world(lab) as (it, service):
        await subscribed(it, service)
        service.answer(500, 503, 429, 500)
        assert await it.core.push.tell("job", "x", "activity", "job:1") is False
        for wait, tries in ((13, 1), (3, 2), (57, 2), (4, 3), (295, 3), (6, 4), (4000, 4)):
            await step(it, wait)
            assert len(service.seen) == tries, wait
        assert service.kept == [] and it.core.push._waiting == {}
        for kind in ("access", "change", "forward"):
            service.answer(500)
            await it.core.push.tell(kind, "x")
        sent = len(service.seen)
        await step(it, 400)
        assert len(service.seen) == sent


@scenario
async def test_the_service_may_say_when(lab):
    async with world(lab) as (it, service):
        await subscribed(it, service)
        service.answer(429, after=100)
        await it.core.push.tell("job", "x", "activity", "job:1")
        await step(it, 95)
        assert len(service.seen) == 1
        await step(it, 6)
        assert service.seen == [429, 201] and it.core.push._waiting == {}


@scenario
async def test_the_newest_of_a_tag_takes_the_place_of_the_one_that_waits(lab):
    async with world(lab) as (it, service):
        await subscribed(it, service)
        service.answer(500, 500)
        await it.core.push.tell("away", "girni has not answered since 10:00.", "", "away:girni")
        await it.core.push.tell("away", "girni answers again.", "", "away:girni", True)
        await step(it, 16)
        await step(it, 61)
        await step(it, 301)
        assert [one["body"] for one in service.shown()] == ["girni answers again."] and service.seen == [500, 500, 201]
        service.answer(500)
        await it.core.push.tell("away", "girni has not answered since 11:00.", "", "away:girni")
        await it.core.push.tell("away", "girni answers again.", "", "away:girni", True)
        await step(it, 16)
        assert [one["body"] for one in service.shown()] == ["girni answers again."] * 2


@scenario
async def test_nothing_goes_out_after_the_lock_although_it_was_waiting(lab):
    async with world(lab) as (it, service):
        phone = await subscribed(it, service)
        service.answer(500)
        await it.core.push.tell("job", "x", "activity", "job:1")
        await phone.who.act("vpc.lock_all")
        assert it.core.push._waiting == {}
        await phone.who.unlock()  # at once, before it would have been tried again
        await hand_in(phone.who, phone.sub)
        await step(it, 16)
        await step(it, 400)
        assert service.seen == [500]
        # and one that is on its way in the very moment
        push = it.core.push
        build = message.build

        def locked(*given):
            it.core.lock_all()
            return build(*given)

        pusher.message.build = locked
        try:
            assert await push.tell("access", "x") is False
        finally:
            pusher.message.build = build
        assert service.seen == [500]


@scenario
async def test_at_most_fifty_wait(lab):
    async with world(lab) as (it, service):
        await subscribed(it, service)
        it.core.push._enough = lambda *_: True
        service.answer(*[500] * 60)
        for number in range(60):
            await it.core.push.tell("job", str(number), "activity", f"job:{number}")
        assert len(it.core.push._waiting) == 50
        await step(it, 16)
        await it.settle(lambda: len(service.kept) == 50)
        assert {one["body"] for one in service.shown()} == {str(number) for number in range(10, 60)}


@pytest.mark.parametrize("status", [404, 410])
@scenario
async def test_a_dead_subscription_goes_by_itself_and_not_one_that_came_meanwhile(lab, status):
    async with world(lab) as (it, service):
        phone = await subscribed(it, service)
        service.answer(status)
        assert await it.core.push.tell("job", "x") is False
        assert it.core.devices.all[phone.id]["push"] == {"kinds": ALL, "quiet": "", "sub": None}
        assert await it.op("read", what="push") == {"wanted": []}
        await it.core.push.tell("job", "x")
        assert service.seen == [status]
        await hand_in(phone.who, phone.sub)
        fresh = service.subscribe(phone.key)
        service.answer(status, seconds=0.3)
        telling = asyncio.ensure_future(it.core.push.tell("job", "x"))
        await asyncio.sleep(0.1)
        await hand_in(phone.who, fresh)
        await telling
        assert it.core.devices.all[phone.id]["push"]["sub"] == fresh


# quiet hours and limits


QUIET = {  # quiet hours: the times that lie in them, and those that do not
    "22:30-07:00": (("22:30", "23:59", "00:00", "06:59"), ("22:29", "07:00", "12:00")),
    "12:00-13:00": (("12:00", "12:59"), ("11:59", "13:00", "00:00")),
    "": ((), ("03:00",)),
}


@pytest.mark.parametrize("zone", [("UTC", 0), ("Asia/Kolkata", 19800)])
def test_quiet_hours_are_those_of_the_pc_also_over_midnight(monkeypatch, zone):
    monkeypatch.setenv("TZ", zone[0])  # changed while the program runs
    for quiet, (inside, outside) in QUIET.items():
        for at in (*inside, *outside):
            moment = calendar.timegm(time.strptime(f"2026-12-23 {at}", "%Y-%m-%d %H:%M")) - zone[1]
            assert message.in_quiet_hours(quiet, moment) is (at in inside), (quiet, at)
    monkeypatch.undo()
    time.tzset()


@scenario
async def test_in_quiet_hours_only_access_makes_a_sound(lab, monkeypatch):
    async with world(lab) as (it, service):
        await subscribed(it, service)
        monkeypatch.setattr(message, "in_quiet_hours", lambda quiet, _: True)
        for kind in ("job", "change", "access"):
            assert await it.core.push.tell(kind, "x") is True
        assert [one["silent"] for one in service.shown()] == [True, True, False]
        assert [one["headers"]["Urgency"] for one in service.kept] == ["normal", "normal", "high"]


@scenario
async def test_thirty_an_hour_for_one_device_and_access_does_not_count(lab, capfd):
    async with world(lab) as (it, service):
        phone = await subscribed(it, service)
        for number in range(31):
            assert await it.core.push.tell("job", str(number)) is (number < 30)
        assert await it.core.push.tell("access", "x") is True
        await phone.who.act("push.test")
        it.pass_time(3601)
        assert await it.core.push.tell("job", "x") is True
        assert "left out: thirty an hour" in capfd.readouterr().err


@scenario
async def test_the_journal_holds_no_address_and_no_text(lab, capfd):
    async with world(lab) as (it, service):
        phone = await subscribed(it, service)
        for status in (500, 403, 413, 410):
            service.answer(status)
            await it.core.push.tell("access", "a very private text", "paired", "paired")
        said = capfd.readouterr().err
        assert "status 500" in said and "status 403 BadJwtToken" in said and "status 413" in said
        for secret in ("private text", "/send/", phone.sub["auth"], phone.sub["p256dh"], "vapid"):
            assert secret not in said


# the test that he sends himself


@scenario
async def test_the_test_goes_to_this_device_at_once_and_says_what_came_back(lab, monkeypatch):
    async with world(lab) as (it, service):
        phone = await subscribed(it, service, kinds=["disk"], quiet="22:30-07:00")
        await subscribed(it, service, "second")
        await it.settle(lambda: it.telegram.calls)
        monkeypatch.setattr(message, "in_quiet_hours", lambda *_: True)
        service.kept.clear()
        assert (await phone.who.act("push.test"))["result"] is True
        (shown,) = service.shown()
        assert (shown["body"], shown["silent"], service.kept[0]["endpoint"]) == (
            "This is a test from mercy.",
            False,
            phone.sub["endpoint"],
        )
        for status in (500, 403, 410):
            service.answer(status)
            assert (await refused(phone.who.act("push.test"), "failed")).msg == f"The push service said {status}."
        await refused(phone.who.act("push.test"), "not_found")
        await hand_in(phone.who, phone.sub)
        service.close()
        assert (await refused(phone.who.act("push.test"), "failed")).msg == "The push service did not answer."
