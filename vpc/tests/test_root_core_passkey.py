"""Browsers that unlock with a passkey: what WebAuthn's answer has to hold, the daily PIN, how long it lasts."""

import pytest

from vpc.common.protocol import VpcError, unb64u
from vpc.tests.fixtures.rootdevices import PIN  # noqa: F401
from vpc.tests.fixtures.rootlab import browser, lab, refused, scenario, telegram  # noqa: F401


async def make(phone, name: str = "", **more) -> dict:
    """navigator.credentials.create() and the signed act passkey_register, with the PIN in its seal."""
    asked = await phone.lab.op("passkey_options", sid=phone.sid)
    given = {"challenge": asked["challenge"], "origin": phone.origin, "rp": asked["rp_id"], **more}
    made = phone.lab.browser("passkey_create", name=name or phone.name, **given)
    assert await phone.act("passkey_register", made, seal=phone.seal(pin=PIN)) == {"result": True}
    return made


async def show(phone, name: str = "", **more) -> dict:
    """navigator.credentials.get() and `unlock`."""
    asked = await phone.lab.op("passkey_options", sid=phone.sid)
    given = {"challenge": asked["challenge"], "origin": phone.origin, "rp": asked["rp_id"], **more}
    return await phone.unlock(passkey=phone.lab.browser("passkey_get", name=name or phone.name, **given))


@pytest.mark.parametrize("rsa", [False, True])
@scenario
async def test_a_computer_unlocks_with_its_passkey_and_once_a_day_the_pin(lab, rsa):
    async with lab() as it:
        pc = await it.ready("pc", tg=False, platform="browser")
        await make(pc, rsa=rsa)
        assert (await pc.auth())["methods"] == ["passkey"]
        await pc.act("auth.lock")
        assert set(await show(pc)) == {"unlocked_until", "epoch"}  # the PIN of today was typed at the pairing
        until = (await it.op("check", sid=pc.sid))["unlocked_until"]
        assert abs(until - it.core.clock.wall() - 900) < 3  # a computer: fifteen minutes without use
        it.pass_time(86400)
        await pc.auth()
        assert await show(pc) == {"unlocked_until": None, "need": "pin"}
        assert (await it.op("check", sid=pc.sid))["unlocked"] is False
        assert (await pc.unlock())["unlocked_until"]
        await pc.act("auth.lock")
        assert "need" not in await show(pc)


@scenario
async def test_a_phone_in_the_browser_stays_open_four_hours(lab):
    async with lab() as it:
        phone = await it.ready("web", tg=False, platform="android")
        assert (await phone.auth())["device"]["phone"] is True
        await make(phone)
        await phone.act("auth.lock")
        until = (await show(phone))["unlocked_until"]
        assert abs(until - it.core.clock.wall() - 4 * 3600) < 3
        it.pass_time(29 * 86400)
        await phone.auth()
        assert "need" not in await show(phone)
        it.pass_time(86400)
        await phone.auth()
        assert (await show(phone))["need"] == "pin"


@scenario
async def test_a_passkey_is_added_by_a_signed_act_only(lab):
    """The agent runs as him: an operation of its own would let any of his programs add a passkey to an unlocked browser."""
    async with lab() as it:
        pc = await it.ready("pc", tg=False, platform="browser")
        asked = await it.op("passkey_options", sid=pc.sid)
        given = {"challenge": asked["challenge"], "origin": pc.origin, "rp": asked["rp_id"]}
        made = it.browser("passkey_create", name="pc", **given)
        await refused(it.op("passkey_register", sid=pc.sid, **made), "unknown_action")
        assert it.core.store.devices["passkeys"] == {}


@scenario
async def test_the_pin_alone_never_opens_a_browser_that_has_a_passkey(lab):
    async with lab() as it:
        pc = await it.ready("pc", tg=False, platform="browser")
        await make(pc)
        await pc.act("auth.lock")
        await refused(pc.unlock(), "refused")
        assert it.core.store.state["wrong"] == {}
        it.pass_time(86400)
        await pc.auth()
        await show(pc)
        await pc.auth()  # another connection: the passkey is to be shown there
        await refused(pc.unlock(), "refused")
        await show(pc)
        it.pass_time(301)
        await refused(pc.unlock(), "refused")
        await show(pc)
        await pc.unlock()
        await refused(pc.act("vpc.pair.code", seal=pc.seal(pin=PIN)), "refused")


@scenario
async def test_a_mistyped_daily_pin_does_not_cost_the_passkey_that_was_just_shown(lab):
    async with lab() as it:
        pc = await it.ready("pc", tg=False, platform="browser")
        await make(pc)
        await pc.act("auth.lock")
        it.pass_time(86400)
        await pc.auth()
        assert (await show(pc))["need"] == "pin"
        assert (await refused(pc.unlock(pin="999111"), "wrong_pin")).extra == {"tries_left": 4}
        assert (await pc.unlock())["unlocked_until"]  # the app is still asking for the PIN, so it must take it


@pytest.mark.parametrize(
    "change",
    [
        {"flags": 0x01},
        {"flags": 0x04},
        {"rp": "docketrun.in"},
        {"rp": "pc-girni.docketrun.in"},
        {"challenge": "A" * 43},
        {"origin": "https://pc-girni.docketrun.in"},
        {"origin": "https://girni.pc.docketrun.in"},
        {"origin": "http://pc.docketrun.in"},
        {"more": {"crossOrigin": True}},
        {"more": {"topOrigin": "https://evil.example"}},
        {"more": {"type": "webauthn.create"}},
    ],
)
@scenario
async def test_an_answer_that_is_not_for_this_question_and_page_is_refused(lab, change):
    async with lab() as it:
        pc = await it.ready("pc", tg=False, platform="browser")
        await make(pc)
        await pc.act("auth.lock")
        await refused(show(pc, **change), "refused")
        assert (await it.op("check", sid=pc.sid))["unlocked"] is False


@pytest.mark.parametrize(
    "change",
    [
        {"flags": 0x41},
        {"flags": 0x05},
        {"rp": "docketrun.in"},
        {"challenge": "A" * 43},
        {"origin": "https://evil.example"},
        {"more": {"type": "webauthn.get"}},
    ],
)
@scenario
async def test_a_passkey_made_elsewhere_is_not_taken(lab, change):
    async with lab() as it:
        pc = await it.ready("pc", tg=False, platform="browser")
        await refused(make(pc, **change), "refused")
        assert it.core.store.devices["passkeys"] == {}


@scenario
async def test_a_question_is_answered_once_within_two_minutes_and_by_its_own_session(lab):
    async with lab() as it:
        pc, other = [await it.ready(name, tg=False, platform="browser") for name in ("pc", "other")]
        await make(pc)
        await pc.act("auth.lock")
        asked = await it.op("passkey_options", sid=pc.sid)
        given = {"challenge": asked["challenge"], "origin": pc.origin, "rp": asked["rp_id"]}
        answer = it.browser("passkey_get", name="pc", **given)
        await refused(other.unlock(passkey=answer), "refused")
        await pc.unlock(passkey=answer)
        await refused(pc.unlock(passkey=answer), "refused")
        asked = await it.op("passkey_options", sid=pc.sid)
        it.pass_time(121)
        await refused(
            pc.unlock(passkey=it.browser("passkey_get", name="pc", **{**given, "challenge": asked["challenge"]})),
            "refused",
        )


@scenario
async def test_a_copied_passkey_shows_by_its_counter(lab):
    async with lab() as it:
        pc = await it.ready("pc", tg=False, platform="browser")
        await make(pc)
        await show(pc, count=5)
        await refused(show(pc, count=5), "refused")
        await refused(show(pc), "refused")
        await show(pc, count=6)


@scenario
async def test_the_page_decides_the_host_and_lists_only_its_own_keys(lab):
    async with lab(shared=True) as it:
        one = await it.ready("one", tg=False, platform="browser", page="mercy")
        two = await it.ready("two", tg=False, platform="browser", page="girni")
        made = await make(one)
        first, second = [await it.op("passkey_options", sid=p.sid) for p in (one, two)]
        assert set(first) == {"challenge", "rp_id", "user_id", "user_name", "exclude", "allow"}
        assert (first["rp_id"], second["rp_id"]) == ("pc.docketrun.in", "pc-girni.docketrun.in")
        assert first["exclude"] == first["allow"] == [made["cred_id"]] and second["allow"] == []
        assert first["user_id"] == second["user_id"] and first["user_name"] == "girni"
        assert len(unb64u(first["user_id"])) == 32  # his, and the same for good: a browser keeps one passkey for each
        await it.again()
        assert it.core.store.devices["user_id"] == first["user_id"]


@scenario
async def test_a_passkey_that_his_password_manager_carries_along_works_in_his_other_browser(lab):
    async with lab() as it:
        one = await it.ready("one", tg=False, platform="browser")
        two = await it.ready("two", tg=False, platform="browser")
        await make(one)
        await show(two, name="one")
        assert (await two.auth())["methods"] == ["passkey"]
        await it.admin("remove", root=False, device=one.device)
        await two.auth()
        await show(two, name="one")  # it is still his
        await it.admin("remove", root=False, device=two.device)
        assert it.core.store.devices["passkeys"] == {}


@scenario
async def test_who_may_not_have_a_passkey(lab):
    async with lab() as it:
        phone, pc = await it.ready(), await it.ready("pc", tg=False, platform="browser")
        with pytest.raises(VpcError):
            await it.op("passkey_options", sid=phone.sid)  # Telegram: PIN and fingerprint
        await pc.act("auth.lock")
        await refused(make(pc), "locked")


@pytest.mark.parametrize("rsa", [False, True])
@scenario
async def test_a_signature_of_another_key_or_over_other_bytes_is_refused(lab, rsa):
    async with lab() as it:
        pc = await it.ready("pc", tg=False, platform="browser")
        await make(pc, rsa=rsa)
        await pc.act("auth.lock")
        it.browser("passkey_create", name="stranger", challenge="A", origin=pc.origin, rp="pc.docketrun.in", rsa=rsa)
        for what in ("stranger", "client_data", "auth_data", "signature", "id"):
            asked = await it.op("passkey_options", sid=pc.sid)
            given = {"challenge": asked["challenge"], "origin": pc.origin, "rp": asked["rp_id"]}
            answer, other = [it.browser("passkey_get", name=name, **given, count=1) for name in ("pc", "stranger")]
            answer |= {"signature": other["signature"]} if what == "stranger" else {}
            if what in ("client_data", "auth_data"):
                more = {"more": {"extra": 1}} if what == "client_data" else {"count": 2}
                answer[what] = it.browser("passkey_get", name="pc", **{**given, "count": 1, **more})[what]
            if what in ("signature", "id"):
                answer[what] = {"signature": "MAA", "id": other["id"]}[what]
            await refused(pc.unlock(passkey=answer), "refused")
        assert (await it.op("check", sid=pc.sid))["unlocked"] is False
