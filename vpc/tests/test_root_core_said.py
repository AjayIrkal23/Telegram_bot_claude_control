"""What he hears and what the log keeps when somebody did not get in, and that the notes about it do not grow for ever."""

import pytest

from vpc.common.protocol import VpcError
from vpc.root import store
from vpc.root.auth import pin as module
from vpc.root.auth import sessions
from vpc.tests.fixtures.rootlab import browser, lab, refused, scenario, telegram  # noqa: F401


@scenario
async def test_he_hears_of_a_pause_and_of_a_removal_and_at_the_twentieth_that_the_pin_is_off(lab):
    async with lab() as it:
        one, other = await it.ready("one"), await it.ready("other")
        for number in range(1, 11):
            with pytest.raises(VpcError):
                await one.unlock(pin="999111")
            if number == 5:
                it.pass_time(901)
                await one.auth()
        await it.settle(lambda: any("10 wrong PINs from one; it was removed." in text for text in it.telegram.texts()))
        assert any("5 wrong PINs from one; it waits 15 minutes." in text for text in it.telegram.texts())
        with it.core.store.edit("state") as new:
            new["wrong_pc"] = [[it.core.clock.now(), "somebody"]] * (module.PC_LIMIT - 1)
        await other.auth()
        assert (await refused(other.unlock(pin="999111"), "locked_out")).extra == {"until": None}  # no "4 tries left"
        await it.settle(lambda: any("20 wrong PINs on mercy within a day" in text for text in it.telegram.texts()))


@scenario
async def test_the_log_names_who_did_not_get_in_and_how_many_it_left_out(lab):
    async with lab() as it:
        phone = await it.ready()
        await it.admin("pair")
        await refused(it.phone("stranger").pair(code="A" * 26), "refused")
        await refused(phone.auth(sig="A" * 86), "bad_signature")
        wrong_code, wrong_key = it.audit("auth_fail")
        assert wrong_code["detail"]["what"] == "pair" and "wrong code" in wrong_code["detail"]["why"]
        assert wrong_code["device"] is None
        assert wrong_key["detail"] == {"what": "auth", "why": "bad_signature"} and wrong_key["device"] == phone.device
        for _ in range(35):
            await refused(it.phone("stranger").auth(), "unknown_device")
        it.pass_time(3601)
        for _ in range(2):
            await refused(it.phone("stranger").auth(), "unknown_device")
        assert [line["detail"].get("more") for line in it.audit("auth_fail")[-3:]] == [None, 7, None]


@scenario
async def test_every_refused_unlock_has_one_line(lab):
    async with lab() as it:
        phone = await it.ready()
        await refused(phone.unlock(pin="999111"), "wrong_pin")
        await refused(phone.unlock(bio="A" * 43), "wrong_token")
        await refused(phone.unlock(passkey={}), "refused")
        told = [(line["detail"], line["device"]) for line in it.audit("unlock_fail")]
        assert told == [
            ({"by": "pin", "count": 1}, phone.device),
            ({"code": "wrong_token"}, phone.device),
            ({"code": "refused"}, phone.device),
        ]


@scenario
async def test_the_use_of_a_device_is_on_the_disk_when_it_logs_in(lab):
    """After a cut its time still runs from there: a browser ends after 90 days without use."""
    async with lab() as it:
        phone = await it.ready()
        it.pass_time(5000)
        await phone.auth()
        entry = store.read(it.core.store.path("devices"))["devices"][phone.device]
        assert abs(entry["last_used"] - it.core.clock.now()) < 30


@scenario
async def test_whoever_asks_for_numbers_without_end_fills_no_memory(lab, monkeypatch):
    async with lab() as it:
        monkeypatch.setattr(sessions, "NONCES_MAX", 3)
        phone = await it.ready()
        first = (await it.op("nonce"))["nonce"]
        for _ in range(3):
            last = (await it.op("nonce"))["nonce"]
        assert len(it.core.sessions._nonces) == 3
        await refused(phone.auth(nonce=first), "bad_args")
        await phone.auth(nonce=last)
        it.pass_time(61)
        it.core.sessions.sweep()
        assert it.core.sessions._nonces == {}
