"""sys.time: a clock that is set wrong would lock him out."""

from datetime import datetime

import pytest

from vpc.common.protocol import VpcError
from vpc.tests.fixtures.rootlab import PIN, browser, lab, refused, scenario, telegram  # noqa: F401


def at(phone, seconds: float, zone=None) -> str:
    """seconds: from the time that the phone's own clock shows (the `n` of its next seal)."""
    moment = datetime.fromtimestamp((phone.number + 1) / 1000 + seconds, zone)
    return moment.isoformat(timespec="seconds")


@scenario
async def test_the_clock_by_the_clock_of_the_phone(lab):
    async with lab() as it:
        phone = await it.ready()
        for seconds in (-30, 0, 590):
            iso = at(phone, seconds)
            await phone.act("sys.time", {"iso": iso}, seal=phone.seal(pin=PIN))
            assert it.argvs()[-1] == ["timedatectl", "set-time", "--", iso.replace("T", " ")]


@scenario
async def test_a_time_with_a_zone_is_the_same_moment_here(lab):
    async with lab() as it:
        phone = await it.ready()
        moment = datetime.fromtimestamp((phone.number + 1) / 1000)
        there = moment.astimezone().isoformat(timespec="seconds")
        await phone.act("sys.time", {"iso": there}, seal=phone.seal(pin=PIN))
        assert it.argvs()[-1][-1] == moment.strftime("%Y-%m-%d %H:%M:%S")


@pytest.mark.parametrize("seconds", [-62, -86400, 610, 19800, 86400 * 400])
@scenario
async def test_a_time_that_would_lock_him_out(lab, seconds):
    """Telegram's proof of who he is counts for hours and never comes from the future: with a wrong clock on the PC
    his phone would not get in again."""
    async with lab() as it:
        phone = await it.ready()
        iso = at(phone, seconds)
        await refused(phone.act("sys.time", {"iso": iso}, seal=phone.seal(pin=PIN)), "refused")
        assert not [argv for argv in it.argvs() if argv[0] == "timedatectl"]


@scenario
async def test_without_a_seal_the_app_asks_again_with_one(lab):
    """danger_minutes lets a D action through without a proof, but then nobody knows what time it is."""
    async with lab() as it:
        await refused(it.verb("sys.time", {"iso": "2026-12-23 10:00:00"}), "need_pin")
        assert it.argvs() == []


@pytest.mark.parametrize("iso", ["", "now", "@0", "2026-13-01T00:00", "10:00", "-1 day", "2026-12-23T10:00:00;x"])
@scenario
async def test_what_is_no_time(lab, iso):
    async with lab() as it:
        phone = await it.ready()
        await refused(phone.act("sys.time", {"iso": iso}, seal=phone.seal(pin=PIN)), "bad_args")
        assert not [argv for argv in it.argvs() if argv[0] == "timedatectl"]


@scenario
async def test_after_it_the_phone_still_gets_in(lab):
    """The clock ran two days ahead and he puts it right: his Telegram must not look two days old now."""
    async with lab() as it:
        phone = await it.ready()
        it.core.clock._base += 2 * 86400
        await phone.unlock()
        with pytest.raises(VpcError):  # what he would meet without it
            await phone.auth()
        await phone.act("sys.time", {"iso": at(phone, 0)}, seal=phone.seal(pin=PIN))
        await phone.auth()
