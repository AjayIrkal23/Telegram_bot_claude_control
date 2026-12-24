"""vpc.chat.files, his yes for files in the chat, in the real vpc-root (contracts 22.5)."""
import asyncio

import pytest

from vpc.tests.fixtures.rootlab import PIN, browser, lab, refused, scenario, telegram  # noqa: F401


async def now(it) -> dict:
    return await it.op("read", what="chat")


@scenario
async def test_the_yes_ends_by_time(lab):
    async with lab() as it:
        phone = await it.ready()
        assert (await now(it))["until"] is None
        await refused(phone.act("vpc.chat.files", {"minutes": 15}), "need_pin")
        await refused(phone.act("vpc.chat.files", {"minutes": 15}, seal=phone.seal(pin="000001")), "wrong_pin")
        assert (await now(it))["until"] is None
        given = await phone.act("vpc.chat.files", {"minutes": 15}, seal=phone.seal(pin=PIN))
        until = given["result"]["until"]
        assert abs(until - it.core.clock.wall() - 900) < 5
        first = await now(it)
        assert abs(first["until"] - until) <= 1 and first == await now(it) | {"until": first["until"]}
        assert {"act": "vpc.chat.files", "args": {"minutes": 15}} in [line["detail"] for line in it.audit("act")]
        it.pass_time(890)
        assert (await now(it))["until"]
        it.pass_time(11)
        ended = await now(it)
        assert ended["until"] is None and ended["word"] is None and ended["locks"] == first["locks"]
        for minutes in (0, 14, 61, 1000, "15", None):
            await refused(phone.act("vpc.chat.files", {"minutes": minutes}, seal=phone.seal(pin=PIN)), "bad_args")


@scenario
async def test_every_yes_is_another_one(lab):
    async with lab() as it:
        words = set()
        for minutes in (5, 60, 5):
            await it.verb("vpc.chat.files", {"minutes": minutes}, proof="pin")
            words.add((await now(it))["word"])
        assert len(words) == 3
        it.pass_time(301)                                   # the last one counts, also when it is shorter
        assert (await now(it))["until"] is None


@pytest.mark.parametrize("end", ["lock_all", "off", "vpc.lock_all", "again"])
def test_lock_everything_off_and_a_restart_end_it(lab, end):
    async def run():
        async with lab() as it:
            phone = await it.ready()
            await phone.act("vpc.chat.files", {"minutes": 60}, seal=phone.seal(pin=PIN))
            before = await now(it)
            assert before["until"]
            if end == "again":
                await it.again()
            elif end == "vpc.lock_all":
                await phone.act("vpc.lock_all")
            else:
                await it.admin(end, root=False)             # as the chat does it
            after = await now(it)
            assert after["until"] is None and after["locks"] != before["locks"]
    asyncio.run(run())


@scenario
async def test_he_takes_it_back_from_any_device_without_a_pin(lab):
    async with lab() as it:
        phone, laptop = await it.ready(), await it.ready("laptop")
        await phone.act("vpc.chat.files", {"minutes": 60}, seal=phone.seal(pin=PIN))
        before = await now(it)
        await laptop.act("auth.lock")
        await refused(laptop.act("vpc.chat.files", {"minutes": 5}), "locked")
        assert (await laptop.act("vpc.chat.close"))["result"] == {"until": None}        # also while it is locked
        assert await now(it) == {"until": None, "word": None, "locks": before["locks"]}
        assert [line["detail"]["act"] for line in it.audit("act")][-1] == "vpc.chat.close"
        assert (await phone.act("vpc.chat.close"))["result"] == {"until": None}         # the second tap finds nothing
        await phone.act("vpc.chat.files", {"minutes": 5}, seal=phone.seal(pin=PIN))
        again = await now(it)
        assert again["until"] and again["word"] != before["word"]


@scenario
async def test_it_asks_at_that_moment(lab):
    """He may let one PIN hold for hours (danger_minutes), but not for this."""
    async with lab(switches={"danger_minutes": 240}) as it:
        phone = await it.ready()
        await phone.act("vpc.chat.files", {"minutes": 5}, seal=phone.seal(pin=PIN))
        await it.admin("lock_all")
        await phone.unlock()
        await refused(phone.act("vpc.chat.files", {"minutes": 5}), "need_pin")
        assert (await now(it))["until"] is None
