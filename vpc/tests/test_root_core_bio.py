"""The fingerprint: a token that turns over, for thirty days, only on the first PC's page; and no secret anywhere."""

import json

import pytest

from vpc.tests.fixtures.rootdevices import PIN  # noqa: F401
from vpc.tests.fixtures.rootlab import browser, lab, refused, scenario, telegram  # noqa: F401
from vpc.tests.fixtures.rootparts import phone_seal  # noqa: F401


@scenario
async def test_the_fingerprint_token_turns_over_at_every_unlock(lab):
    """The Node side opens each reply, and the text inside unlocks."""
    async with lab() as it:
        phone = await it.ready()
        first = phone.reply((await it.op("bio_enroll", sid=phone.sid, seal=phone_seal(phone, pin=PIN)))["reply"])["bio"]
        await phone.act("auth.lock")
        assert "bio" in (await phone.auth())["methods"]
        got = await phone.unlock(bio=first)
        assert abs(got["unlocked_until"] - it.core.clock.wall() - 4 * 3600) < 3  # a phone: four hours
        second = phone.reply(got["reply"])["bio"]
        assert second != first
        third = phone.reply((await phone.unlock(bio=first))["reply"])["bio"]  # the answer had been lost
        await refused(phone.unlock(bio=second), "wrong_token")
        await phone.unlock(bio=third)
        await refused(phone.unlock(bio=first), "wrong_token")
        await refused(phone.unlock(bio="rubbish"), "wrong_token")
        assert it.core.store.state["wrong"] == {}  # none of it counts as a wrong PIN
        raw = it.core.store.path("devices").read_text()
        assert third not in raw and first not in raw


@scenario
async def test_a_fingerprint_ends_after_thirty_days_and_with_lock_all(lab):
    async with lab() as it:
        phone = await it.ready()
        token = phone.reply((await it.op("bio_enroll", sid=phone.sid, seal=phone_seal(phone, pin=PIN)))["reply"])["bio"]
        for _ in range(29):
            it.pass_time(86400)
            await phone.auth()
            token = phone.reply((await phone.unlock(bio=token))["reply"])["bio"]  # new tokens do not make it longer
        it.pass_time(86400 + 5)
        assert (await phone.auth())["methods"] == ["pin"]
        await refused(phone.unlock(bio=token), "wrong_token")


@scenario
async def test_only_the_first_pcs_page_gets_a_fingerprint(lab):
    async with lab(shared=True) as it:
        good, bad = await it.ready("good", page="mercy"), await it.ready("bad", page="girni")
        web = await it.ready("web", tg=False, platform="browser")
        await it.op("bio_enroll", sid=good.sid, seal=good.seal(pin=PIN))
        await refused(it.op("bio_enroll", sid=bad.sid, seal=bad.seal(pin=PIN)), "refused")
        await refused(it.op("bio_enroll", sid=web.sid, seal=web.seal(pin=PIN)), "refused")
        await refused(it.op("bio_enroll", sid=good.sid, seal=good.seal()), "need_pin")
        await refused(it.op("bio_enroll", sid=good.sid, seal=good.seal(pin="999111")), "wrong_pin")


@pytest.mark.parametrize("lock", ["idle", "auth.lock", "lock_all"])
@scenario
async def test_a_pin_that_was_sealed_before_a_lock_makes_no_fingerprint_after_it(lab, lock):
    """The question "next time?" may still stand open on the phone, with the PIN of the unlock sealed a second time."""
    async with lab() as it:
        phone = await it.ready()
        waiting = phone.seal(pin=PIN)
        if lock == "idle":
            it.pass_time(3 * 3600)
        elif lock == "auth.lock":
            await phone.act("auth.lock")
        else:
            await it.admin("lock_all", root=False)
        await refused(it.op("bio_enroll", sid=phone.sid, seal=waiting), "locked")
        assert it.core.devices.all[phone.device]["bio"] is None
        await phone.unlock()
        await it.op("bio_enroll", sid=phone.sid, seal=phone.seal(pin=PIN))
        assert (await phone.auth())["methods"] == ["pin", "bio"]


@scenario
async def test_no_pin_and_no_token_in_log_error_or_file(lab, capfd):
    async with lab() as it:
        phone = await it.ready()
        await refused(phone.unlock(pin="secret-999"), "wrong_pin")
        token = phone.reply((await it.op("bio_enroll", sid=phone.sid, seal=phone_seal(phone, pin=PIN)))["reply"])["bio"]
        await phone.act("auth.pin.change", {}, seal=phone.seal(pin=PIN, new_pin="other-secret-1"))
        code = phone.reply((await phone.act("vpc.pair.code", seal=phone.seal(pin="other-secret-1")))["result"]["reply"])
        said = capfd.readouterr().err + json.dumps(it.audit()) + json.dumps(it.telegram.calls)
        said += "".join(p.read_text(errors="replace") for p in (it.folder / "state").rglob("*.json"))
        for secret in ("secret-999", "other-secret-1", PIN, token, code["code"]):
            assert secret not in said


@scenario
async def test_changing_the_pin_locks_the_others_and_ends_every_fingerprint(lab):
    async with lab() as it:
        phone, other = await it.ready(), await it.ready("other")
        token = other.reply((await it.op("bio_enroll", sid=other.sid, seal=phone_seal(other, pin=PIN)))["reply"])["bio"]
        await refused(phone.act("auth.pin.change", seal=phone.seal(new_pin="better-1")), "need_pin")
        await refused(phone.act("auth.pin.change", seal=phone.seal(pin="999111", new_pin="better-1")), "wrong_pin")
        await phone.act("auth.pin.change", seal=phone.seal(pin=PIN, new_pin="better-1"))
        assert (await it.op("check", sid=phone.sid))["unlocked"]
        assert not (await it.op("check", sid=other.sid))["unlocked"]
        await refused(other.unlock(bio=token), "wrong_token")
        await refused(other.unlock(), "wrong_pin")
        await other.unlock(pin="better-1")
