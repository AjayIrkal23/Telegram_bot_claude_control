"""What is over stays over: a device that is removed and connected anew, a pause that a finger does not go around, a PIN
whose file is lost, a browser that was let in at the last moment."""

import json

import pytest

from vpc.root.auth import devices
from vpc.root.auth import pin as module
from vpc.tests.fixtures.rootdevices import PIN  # noqa: F401
from vpc.tests.fixtures.rootlab import browser, lab, refused, scenario, telegram  # noqa: F401
from vpc.tests.fixtures.rootparts import Asking, approve, phone_seal, record, taken  # noqa: F401

COWSAY = {"names": ["cowsay"]}


@pytest.mark.parametrize("how", ["removed first", "over the old one"])
@scenario
async def test_connected_anew_it_is_locked_and_its_old_window_is_over(lab, how):
    async with lab() as it:
        phone = await it.ready()
        old = phone.sid
        it.events.clear()
        if how == "removed first":
            await it.admin("remove", root=False, device=phone.device)
        await phone.pair()
        assert it.events == [{"event": "locked", "sid": old, "reason": "revoked"}]
        await refused(it.op("check", sid=old), "locked")
        assert (await phone.auth())["unlocked_until"] is None
        await refused(phone.act("vpc.audit", {"limit": 5}), "locked")


@scenario
async def test_a_browser_that_comes_back_by_number_brings_no_old_proof(lab):
    """The number is his phone's proof. That this browser typed the PIN an hour ago counts for nothing any more."""
    async with lab(switches={"danger_minutes": 240}) as it:
        phone, pc = await it.ready(), await it.ready("pc", tg=False, platform="browser")
        record(it, "pkg.apt.remove")
        await pc.act("pkg.apt.remove", COWSAY)
        await it.admin("remove", root=False, device=pc.device)
        back = await Asking(it, "pc").ask()
        await approve(phone, back.number)
        await back.phone.auth(nonce=back.nonce)
        await refused(back.phone.act("pkg.apt.remove", COWSAY), "need_pin")


@scenario
async def test_sixty_devices_are_enough_and_one_of_them_may_come_again(lab, monkeypatch):
    async with lab() as it:
        monkeypatch.setattr(devices, "MAX", 2)
        one = await it.ready("one")
        await it.ready("two")
        await refused(it.phone("three").pair(), "refused")
        await one.pair()
        assert len(it.core.devices.all) == 2


@scenario
async def test_as_many_browsers_as_may_be_leave_his_phone_its_place(lab):
    async with lab(switches={"max_browsers": 1}) as it:
        await it.ready("pc", tg=False, platform="browser")
        await refused(it.phone("another", tg=False, platform="browser").pair(), "refused")
        await it.phone().pair()


@scenario
async def test_what_was_removed_hears_so_also_after_another_came_again(lab):
    """The app shows "removed", and not that this PC never knew it."""
    async with lab() as it:
        one, two = await it.ready("one"), await it.ready("two")
        for phone in (one, two):
            await it.admin("remove", root=False, device=phone.device)
        await one.pair()
        await one.auth()
        await refused(two.auth(), "revoked")
        await refused(it.phone("three").auth(), "unknown_device")


@scenario
async def test_a_device_that_has_to_wait_does_not_go_around_it_with_a_finger(lab):
    async with lab() as it:
        phone = await it.ready()
        token = phone.reply((await it.op("bio_enroll", sid=phone.sid, seal=phone_seal(phone, pin=PIN)))["reply"])["bio"]
        seen = record(it, "pkg.apt.remove")
        for number in range(5):
            await refused(phone.unlock(pin="999111"), "locked_out" if number == 4 else "wrong_pin")
        await refused(phone.unlock(bio=token), "locked_out")
        await refused(phone.act("pkg.apt.remove", COWSAY, seal=phone.seal(bio=token)), "locked_out")
        assert seen == []
        it.pass_time(901)
        await phone.auth()
        await phone.unlock(bio=token)


@scenario
async def test_the_right_pin_as_the_twentieth_try_leaves_the_pin_on(lab):
    async with lab() as it:
        phone = await it.ready()
        with it.core.store.edit("state") as new:
            new["wrong_pc"] = [[it.core.clock.now(), "somebody"]] * (module.PC_LIMIT - 1)
        await phone.unlock()
        await phone.unlock()
        assert (await phone.auth())["methods"] == ["pin"]


@pytest.mark.parametrize("who", ["the installer", "root here"])
@scenario
async def test_a_pin_whose_file_is_lost_later_is_not_no_pin(lab, who):
    """Otherwise any paired device could choose the PIN of the PC."""
    it = lab()
    path = it.folder / "state" / "pin.json"
    if who == "the installer":
        path.parent.mkdir()
        path.write_text(json.dumps(module.make(PIN)))
        path.chmod(0o600)
    async with it:
        if who == "root here":
            await it.admin("pin", new_pin=PIN)
        phone = it.phone()
        await phone.pair()
        await phone.auth()
        await phone.unlock()
        path.unlink()
        await it.again()
        await phone.auth()
        await refused(phone.act("auth.pin.set", seal=phone.seal(new_pin="mine-now")), "refused")


@scenario
async def test_a_pc_without_a_pin_that_was_started_again_still_takes_the_first_one(lab):
    async with lab() as it:
        phone = it.phone()
        await phone.pair()
        for _ in range(2):
            await it.again()
            await phone.auth()
        await phone.act("auth.pin.set", seal=phone.seal(new_pin=PIN))
        await phone.unlock()


@scenario
async def test_let_in_at_the_last_moment_a_browser_still_gets_in_and_hears_no_no(lab):
    async with lab() as it:
        phone = await it.ready()
        new = await Asking(it).ask()
        await taken(it)
        it.pass_time(298)
        await approve(phone, new.number)
        it.pass_time(30)
        await new.phone.auth(nonce=new.nonce)
        it.pass_time(700)
        it.core.web.sweep()
        assert [e["approved"] for e in it.events if e["event"] == "web_result"] == [True]
        assert it.core.store.state["web"]["unanswered"] == 0
