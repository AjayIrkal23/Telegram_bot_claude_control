"""The proof that one dangerous action asks for: which of them do, that each is really checked, and what happens when he
locks or leaves while it is checked."""

import pytest

from vpc.tests.fixtures.rootdevices import PIN  # noqa: F401
from vpc.tests.fixtures.rootlab import browser, lab, refused, scenario, telegram  # noqa: F401
from vpc.tests.fixtures.rootparts import Asking, approve, phone_seal, record  # noqa: F401
from vpc.tests.test_root_core_edges import meanwhile
from vpc.tests.test_root_core_passkey import make

REMOVE, COWSAY = "pkg.apt.remove", {"names": ["cowsay"]}


async def finger(phone) -> str:
    """The first token of the fingerprint."""
    seal = phone_seal(phone, pin=PIN)
    return phone.reply((await phone.lab.op("bio_enroll", sid=phone.sid, seal=seal))["reply"])["bio"]


async def shown(pc) -> dict:
    """The passkey's answer to a new question."""
    asked = await pc.lab.op("passkey_options", sid=pc.sid)
    given = {"challenge": asked["challenge"], "origin": pc.origin, "rp": asked["rp_id"]}
    return pc.lab.browser("passkey_get", name=pc.name, **given)


@scenario
async def test_a_finger_proves_an_action_only_when_its_token_is_right(lab):
    async with lab() as it:
        phone, seen = await it.ready(), record(it, REMOVE)
        token = await finger(phone)
        for wrong in ("A" * 43, "", token[:-2] + "AA"):
            await refused(phone.act(REMOVE, COWSAY, seal=phone.seal(bio=wrong)), "wrong_token")
        assert seen == []
        await phone.act(REMOVE, COWSAY, seal=phone.seal(bio=token))
        await phone.unlock(bio=token)  # an action does not use it up
        assert len(seen) == 1


@scenario
async def test_a_passkey_proves_an_action_only_with_a_fresh_and_right_answer(lab):
    async with lab() as it:
        pc, seen = await it.ready("pc", tg=False, platform="browser"), record(it, REMOVE)
        await make(pc)
        answer = await shown(pc)
        await refused(pc.act(REMOVE, COWSAY, seal=pc.seal(passkey={**answer, "signature": "MAA"})), "refused")
        await refused(pc.act(REMOVE, COWSAY, seal=pc.seal(passkey=answer)), "refused")  # the question is spent
        await refused(pc.act(REMOVE, COWSAY, seal=pc.seal(pin=PIN)), "refused")
        assert seen == []
        await pc.act(REMOVE, COWSAY, seal=pc.seal(passkey=await shown(pc)))
        assert len(seen) == 1


@scenario
async def test_only_the_present_pin_changes_the_pin(lab):
    """Whoever has the open phone in his hand and its finger must not shut him out of his PC."""
    async with lab(switches={"danger_minutes": 240}) as it:
        phone, pc = await it.ready(), await it.ready("pc", tg=False, platform="browser")
        await make(pc)
        token, entry = await finger(phone), it.core.pins._entry
        await refused(phone.act("auth.pin.change", seal=phone.seal(bio=token, new_pin="mine-now")), "need_pin")
        await refused(pc.act("auth.pin.change", seal=pc.seal(passkey=await shown(pc), new_pin="mine-now")), "need_pin")
        await refused(phone.act("auth.pin.change", seal=phone.seal(new_pin="mine-now")), "need_pin")
        assert it.core.pins._entry is entry


@scenario
async def test_a_browser_with_a_passkey_changes_the_pin_when_the_passkey_opened_it(lab):
    """The PIN alone opens such a browser never, so it does not change the PIN there either."""
    async with lab() as it:
        pc = await it.ready("pc", tg=False, platform="browser")
        await make(pc)  # and it is still open by the PIN of before
        await refused(pc.act("auth.pin.change", seal=pc.seal(pin=PIN, new_pin="another-pin-9")), "refused")
        await pc.act("auth.lock")
        await pc.unlock(passkey=await shown(pc))
        await pc.act("auth.pin.change", seal=pc.seal(pin=PIN, new_pin="another-pin-9"))
        await refused(pc.act(REMOVE, COWSAY, seal=pc.seal(pin="another-pin-9")), "refused")


@scenario
async def test_the_daily_pin_after_the_passkey_opens_as_long_as_the_passkey_itself(lab):
    async with lab() as it:
        phone = await it.ready("web", tg=False, platform="android")
        await make(phone)
        await phone.act("auth.lock")
        it.pass_time(30 * 86400)
        await phone.auth()
        assert (await phone.unlock(passkey=await shown(phone)))["need"] == "pin"
        until = (await phone.unlock())["unlocked_until"]
        assert abs(until - it.core.clock.wall() - 4 * 3600) < 3
        await refused(phone.unlock(), "refused")  # that passkey was good for one PIN


@pytest.mark.parametrize("what", ["locked", "his window closed"])
@pytest.mark.parametrize("way", ["action", "unlock", "bio_enroll"])
@scenario
async def test_what_ends_while_the_pin_is_checked_stays_ended(lab, monkeypatch, way, what):
    async with lab() as it:
        phone, seen = await it.ready(), record(it, REMOVE)

        async def ends(device):
            it.core.sessions.lock(device, "revoked") if what == "locked" else await it.op("end", sid=phone.sid)

        meanwhile(it, monkeypatch, ends)
        works = {
            "action": lambda: phone.act(REMOVE, COWSAY, seal=phone.seal(pin=PIN)),
            "unlock": lambda: phone.unlock(),
            "bio_enroll": lambda: it.op("bio_enroll", sid=phone.sid, seal=phone.seal(pin=PIN)),
        }
        await refused(works[way](), "locked")
        assert seen == [] and it.core.devices.all[phone.device]["bio"] is None


@scenario
async def test_a_seal_without_a_proof_asks_for_one_or_leans_on_a_young_one(lab):
    async with lab(switches={"danger_minutes": 5}) as it:
        phone, seen = await it.ready(), record(it, REMOVE)
        await refused(phone.unlock(secret={"a": "b"}), "need_pin")
        await phone.act(REMOVE, COWSAY, seal=phone.seal(secret={"a": "b"}))
        assert seen[0][1] == {"a": "b"}
        it.pass_time(301)
        await refused(phone.act(REMOVE, COWSAY, seal=phone.seal(secret={"a": "b"})), "need_pin")
        assert len(seen) == 1


@scenario
async def test_a_browser_has_no_finger_and_a_guest_no_passkey(lab):
    async with lab() as it:
        phone, pc = await it.ready(), await it.ready("pc", tg=False, platform="browser")
        assert "only in Telegram" in (await refused(pc.unlock(bio=await finger(phone)), "refused")).msg
        guest = await Asking(it, own=False).ask()
        await approve(phone, guest.number)
        await guest.phone.auth(nonce=guest.nonce)
        assert "only signed in for today" in (await refused(make(guest.phone), "refused")).msg     # contracts 5.3


@scenario
async def test_a_pc_whose_packages_are_only_listed_does_everything_else(lab):
    async with lab(switches={"updates": "list_only"}) as it:
        phone, autoconnect = await it.ready(), {"uuid": "1" * 36, "on": True, "priority": 0}
        for act, args, allowed in (
            (REMOVE, COWSAY, False),
            ("sys.auto_updates", {"on": True}, False),
            ("sys.auto_updates", {"on": False}, True),
            ("pkg.apt.refresh", {}, True),
            ("net.autoconnect", autoconnect, True),
        ):
            seen = record(it, act)
            work = phone.act(act, args, seal=phone.seal(pin=PIN))
            if allowed:
                await work
            else:
                assert "only listed" in (await refused(work, "refused")).msg
            assert bool(seen) == allowed, act
