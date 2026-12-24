"""What a session and an unlock are worth, how long they last, and what ends them."""

import asyncio

import pytest

from vpc.tests.fixtures.rootdevices import PIN  # noqa: F401
from vpc.tests.fixtures.rootlab import browser, lab, refused, scenario, telegram  # noqa: F401
from vpc.tests.fixtures.rootparts import phone_seal  # noqa: F401


@pytest.mark.parametrize(
    "platform, tg, minutes", [("android", True, 15), ("tdesktop", True, 15), ("browser", False, 15)]
)
@scenario
async def test_an_unlock_by_pin_ends_after_fifteen_minutes_without_use(lab, platform, tg, minutes):
    async with lab() as it:
        phone = await it.ready(platform=platform, tg=tg)
        for _ in range(3):
            it.pass_time(14 * 60)
            await it.op("active", sid=phone.sid)
        it.pass_time(14 * 60)
        await it.op("check", sid=phone.sid)  # the agent asking is no use of his
        it.pass_time(61)
        assert (await it.op("check", sid=phone.sid))["unlocked"] is False
        await refused(phone.act("vpc.off"), "locked")
        await it.op("active", sid=phone.sid)  # too late to put it off
        assert (await it.op("check", sid=phone.sid))["unlocked"] is False
        await it.settle(lambda: {"event": "locked", "sid": phone.sid, "reason": "idle"} in it.events)


@scenario
async def test_no_unlock_lasts_longer_than_four_hours(lab):
    async with lab() as it:
        phone = await it.ready()
        for _ in range(23):
            it.pass_time(10 * 60)
            await it.op("active", sid=phone.sid)
        assert (await it.op("check", sid=phone.sid))["unlocked"] is True
        it.pass_time(10 * 60 + 1)
        await refused(phone.act("vpc.off"), "locked")
        await it.settle(lambda: {"event": "locked", "sid": phone.sid, "reason": "expired"} in it.events)


@scenario
async def test_the_unlock_belongs_to_the_device_and_not_to_the_connection(lab):
    async with lab() as it:
        phone = await it.ready()
        await it.op("end", sid=phone.sid)
        await refused(it.op("check", sid=phone.sid), "locked")
        assert (await phone.auth())["unlocked_until"]
        await it.again()  # it lives in memory only
        assert (await phone.auth())["unlocked_until"] is None


@scenario
async def test_the_clock_set_back_opens_nothing(lab):
    async with lab() as it:
        phone = await it.ready()
        fresh = it.telegram.init_data(it.core.clock.wall())
        code = (await it.admin("pair"))["code"]
        it.pass_time(13 * 3600)
        await asyncio.sleep(0)
        await refused(it.op("check", sid="x"), "locked")
        assert (await it.op("check", sid=phone.sid))["unlocked"] is False
        it.pass_time(-13 * 3600)  # as if it had never happened
        assert (await it.op("check", sid=phone.sid))["unlocked"] is False
        await refused(it.phone("two", tg=False).pair(code=code), "refused")
        await refused(phone.auth(init_data=fresh), "bad_init_data")
        await it.again()
        await refused(phone.auth(init_data=fresh), "bad_init_data")
        await it.admin("pair")  # root at the PC: this time is right
        await phone.auth(init_data=it.telegram.init_data(it.core.clock.wall()))


@scenario
async def test_lock_all_takes_everything_and_ends_no_session(lab):
    async with lab() as it:
        phone = await it.ready()
        token = phone.reply((await it.op("bio_enroll", sid=phone.sid, seal=phone_seal(phone, pin=PIN)))["reply"])["bio"]
        await it.admin("lock_all", root=False)
        assert {"event": "lock_all"} in it.events
        assert (await it.op("check", sid=phone.sid))["unlocked"] is False
        await refused(phone.unlock(bio=token), "wrong_token")
        await phone.unlock()


@scenario
async def test_off_refuses_everybody_until_root_says_on(lab):
    async with lab() as it:
        phone = await it.ready()
        await it.admin("off", root=False)
        await it.settle(lambda: {"event": "off"} in it.events)
        await refused(it.op("check", sid=phone.sid), "locked")
        await refused(phone.auth(), "door_closed")
        await refused(it.phone("two").pair(), "door_closed")
        await it.again()
        await refused(phone.auth(), "door_closed")
        assert (await it.admin("status"))["on"] is False
        await refused(it.admin("on", root=False), "refused")
        await it.admin("on")
        await phone.auth()


@scenario
async def test_what_an_agent_says_about_a_session_that_has_ended_still_has_its_device(lab):
    async with lab() as it:
        phone = await it.ready()
        await it.op("end", sid=phone.sid)
        await it.op("log", sid=phone.sid, ev="screen_close", detail={"monitor": "DP-4"})
        assert it.audit("screen_close")[0]["device"] == phone.device
