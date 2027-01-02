"""Contracts 22.6: a lock that somebody asked for ends the upload addresses that the agent holds for a device, also when no
browser of that device is open any more to hear `locked`, or it had locked itself before."""
import pytest

from vpc.tests.fixtures.rootdevices import PIN  # noqa: F401
from vpc.tests.fixtures.rootlab import browser, lab, scenario, telegram  # noqa: F401


@pytest.mark.parametrize("how", ["it had locked itself", "its page is closed"])
@scenario
async def test_a_new_pin_ends_what_the_agent_holds_for_the_others(lab, how):
    async with lab() as it:
        phone, pc = await it.ready(), await it.ready("pc", tg=False, platform="browser")
        if how == "its page is closed":
            await it.op("end", sid=pc.sid)
        else:
            it.pass_time(it.core.config.switches["idle_minutes"] * 60 + 5)
            it.core.sessions.sweep()
            await phone.unlock()
        it.events.clear()
        await phone.act("auth.pin.change", seal=phone.seal(pin=PIN, new_pin="another-pin-9"))
        assert {"event": "revoked", "device": pc.device} in it.events
        assert {"event": "revoked", "device": phone.device} not in it.events


@scenario
async def test_the_door_that_he_closes_ends_it_for_a_browser_without_a_page(lab):
    async with lab() as it:
        phone, pc = await it.ready(), await it.ready("pc", tg=False, platform="browser")
        await it.op("end", sid=pc.sid)
        it.events.clear()
        await phone.act("vpc.web.door", {"open": False})
        assert {"event": "revoked", "device": pc.device} in it.events
        assert {"event": "revoked", "device": phone.device} not in it.events


@scenario
async def test_an_unlock_that_runs_out_says_nothing_of_the_kind(lab):
    async with lab() as it:
        phone = await it.ready()
        await it.op("end", sid=phone.sid)
        it.events.clear()
        it.pass_time(it.core.config.switches["idle_minutes"] * 60 + 5)
        it.core.sessions.sweep()
        assert it.events == []
