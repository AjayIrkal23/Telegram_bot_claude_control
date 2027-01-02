"""The bad cases of getting in: something else happens while a PIN is checked, the same thing is typed twice, the
disk takes nothing, a note of ours is lost."""

import pytest
from cryptography.hazmat.primitives import serialization as pem
from cryptography.hazmat.primitives.asymmetric import ec

from vpc.common.protocol import VpcError
from vpc.root import store
from vpc.tests.fixtures.rootdevices import PIN  # noqa: F401
from vpc.tests.fixtures.rootlab import browser, lab, refused, scenario, telegram  # noqa: F401
from vpc.tests.fixtures.rootparts import Asking, approve, phone_seal, record  # noqa: F401

FORM = (pem.Encoding.PEM, pem.PrivateFormat.PKCS8, pem.NoEncryption())
P384 = ec.generate_private_key(ec.SECP384R1()).private_bytes(*FORM).decode()


def meanwhile(it, monkeypatch, then) -> None:
    """then(device) happens while the PIN is being checked."""
    check = it.core.pins.check

    async def slow(device, pin):
        await check(device, pin)
        await then(device)

    monkeypatch.setattr(it.core.pins, "check", slow)


@pytest.mark.parametrize("lock", ["lock_all", "lock"])
@pytest.mark.parametrize("way", ["unlock", "bio_enroll"])
@scenario
async def test_locked_while_the_pin_was_checked_nothing_opens(lab, monkeypatch, way, lock):
    async with lab() as it:
        phone = await it.ready()
        if way == "unlock":                 # a fingerprint is made only while it is unlocked
            await phone.act("auth.lock")

        async def locked(device):
            if lock == "lock":
                it.core.sessions.lock(device, "expired")
            else:
                await it.admin("lock_all", root=False)

        meanwhile(it, monkeypatch, locked)
        work = phone.unlock() if way == "unlock" else it.op("bio_enroll", sid=phone.sid, seal=phone_seal(phone, pin=PIN))
        await refused(work, "locked")
        assert (await it.op("check", sid=phone.sid))["unlocked"] is False
        assert it.core.devices.all[phone.device]["bio"] is None


@scenario
async def test_the_old_unlock_running_out_meanwhile_does_not_refuse_the_new_one(lab, monkeypatch):
    async with lab() as it:
        phone = await it.ready()
        it.pass_time(899)

        async def runs_out(device):
            it.pass_time(2)
            it.core.sessions.sweep()

        meanwhile(it, monkeypatch, runs_out)
        assert (await phone.unlock())["unlocked_until"]


@scenario
async def test_a_number_typed_on_the_phone_is_no_proof_of_the_browser(lab):
    async with lab(switches={"danger_minutes": 240}) as it:
        phone = await it.ready()
        new = await Asking(it).ask()
        await approve(phone, new.number)
        await new.phone.auth(nonce=new.nonce)
        record(it, "pkg.apt.remove")
        args = {"names": ["cowsay"]}
        await refused(new.phone.act("pkg.apt.remove", args), "need_pin")
        await new.phone.act("pkg.apt.remove", args, seal=new.phone.seal(pin=PIN))
        await new.phone.act("pkg.apt.remove", args)  # now it has proved itself


@scenario
async def test_the_same_number_typed_again_is_not_a_wrong_one(lab):
    async with lab() as it:
        phone = await it.ready()
        new = await Asking(it).ask()
        for _ in range(4):
            await approve(phone, new.number)
        assert it.core.store.state["web"]["stop_until"] == 0 and len(it.audit("web_approve")) == 1
        await it.admin("remove", root=False, device=it.browser("device", name="new"))
        await refused(approve(phone, new.number), "not_found")  # it is gone, so nobody shows that number


@scenario
async def test_a_device_that_is_paired_again_has_no_old_wrong_pins(lab):
    async with lab() as it:
        phone = await it.ready()
        for _ in range(4):
            await refused(phone.unlock(pin="999111"), "wrong_pin")
        await phone.pair()
        await phone.auth()
        assert (await refused(phone.unlock(pin="999111"), "wrong_pin")).extra == {"tries_left": 4}


@scenario
async def test_the_fingerprints_are_gone_before_the_new_pin_is_on_the_disk(lab, monkeypatch):
    """A cut between the two must not leave a finger that opens a PC whose PIN was just changed."""
    async with lab() as it:
        phone = await it.ready()
        await it.op("bio_enroll", sid=phone.sid, seal=phone_seal(phone, pin=PIN))
        seen, write = [], store.write

        def watched(path, data):
            if path.name == "pin.json":
                seen.append(it.core.devices.all[phone.device]["bio"])
            write(path, data)

        monkeypatch.setattr(store, "write", watched)
        await it.admin("pin", new_pin="another-pin-9")
        assert seen == [None]


def full(*_):
    raise VpcError("failed", "The disk does not take it.")


@scenario
async def test_a_disk_that_takes_nothing_keeps_no_session_and_no_start_back(lab, monkeypatch):
    async with lab() as it:
        phone = await it.ready()
        guest = await Asking(it, own=False).ask()
        await approve(phone, guest.number)
        await guest.phone.auth(nonce=guest.nonce)
        await phone.auth()
        with monkeypatch.context() as broken:
            broken.setattr(store, "write", full)
            it.core.sessions.end_all()
            assert it.core.sessions._all == {} and list(it.core.devices.all) == [phone.device]
        await phone.auth()
        await phone.unlock()
        guest = await Asking(it, "again", own=False).ask()
        await approve(phone, guest.number)
        with monkeypatch.context() as broken:
            broken.setattr(store, "write", full)
            await it.again()  # vpc-root starts all the same
            assert list(it.core.devices.all) == [phone.device]


@scenario
async def test_every_browser_is_out_also_when_the_disk_does_not_take_it(lab, monkeypatch):
    async with lab() as it:
        phone = await it.ready()
        browsers = [await it.ready(name, tg=False, platform="browser") for name in ("one", "two", "three")]
        with monkeypatch.context() as broken:
            broken.setattr(store, "write", full)
            await refused(phone.act("vpc.devices.remove_browsers"), "failed")  # it may come back at the next start
        assert list(it.core.devices.all) == [phone.device]
        for one in browsers:
            assert {"event": "locked", "sid": one.sid, "reason": "revoked"} in it.events
        assert {line["detail"]["label"] for line in it.audit("remove")} == {"one", "two", "three"}


@pytest.mark.parametrize("why", ["too many devices", "the disk"])
@scenario
async def test_a_right_code_that_could_not_pair_is_still_good(lab, monkeypatch, why):
    """He removes a device, or frees the disk, and types the same code again."""
    async with lab(switches={"max_browsers": 1}) as it:
        old = await it.ready("old", tg=False, platform="browser")
        code = (await it.admin("pair"))["code"]
        new = it.phone("new", tg=False, platform="browser")
        if why == "the disk":
            await it.admin("remove", device=old.device)
        with monkeypatch.context() as broken:
            if why == "the disk":
                broken.setattr(store, "write", full)
            for _ in range(4):  # none of these is a wrong try
                await refused(new.pair(code=code), "failed" if why == "the disk" else "refused")
        if why != "the disk":
            await it.admin("remove", device=old.device)
        await new.pair(code=code)
        await refused(it.phone("another").pair(code=code), "refused")  # and then it is over


@scenario
async def test_a_new_pin_that_is_on_the_disk_is_not_called_failed(lab, monkeypatch):
    """Else he goes on typing the old one, and ten of these remove his phone."""
    async with lab() as it:
        phone, other = await it.ready(), await it.ready("other")
        await refused(other.unlock(pin="999111"), "wrong_pin")
        old, write = it.core.pins._entry, store.write

        def only_the_pin(path, data):
            if path.name == "state.json" and it.core.pins._entry is not old:
                full()
            write(path, data)

        with monkeypatch.context() as broken:
            broken.setattr(store, "write", only_the_pin)
            await phone.act("auth.pin.change", seal=phone.seal(pin=PIN, new_pin="another-pin-9"))
        assert it.core.store.state["wrong"] == {}
        assert (await other.unlock(pin="another-pin-9"))["unlocked_until"]


@scenario
async def test_a_browser_is_let_in_whole_or_not_at_all(lab, monkeypatch):
    """Whatever write fails: no browser that may come in while his chat and the log know nothing of it."""
    async with lab() as it:
        phone, write, answered = await it.ready(), store.write, 0
        for number in range(12):
            # each round asks anew: what earlier ones have left in the limits must not close the door to the next
            it.core.store.edit_quietly("state", lambda new: new["web"].update(
                wrong=0, unanswered=0, stop_until=0, hold=False))
            new = await Asking(it, f"n{number}").ask()
            left, before = [number], len(it.audit("web_approve"))

            def one_fails(path, data, left=left):
                left[0] -= 1
                if left[0] == -1:
                    full()
                write(path, data)

            with monkeypatch.context() as broken:
                broken.setattr(store, "write", one_fails)
                try:
                    await approve(phone, new.number)
                    answered += 1
                except VpcError as error:
                    assert error.code == "failed"
            device = it.browser("device", name=f"n{number}")
            assert (device in it.core.devices.all) == (len(it.audit("web_approve")) > before), number
            if device in it.core.devices.all:
                await it.admin("remove", device=device)
            it.pass_time(700)
            await phone.auth()
            await phone.unlock()
        assert answered > 3


@pytest.mark.parametrize("how", ["rubbish", "gone", "another kind"])
@scenario
async def test_a_new_key_of_the_pc_is_said_because_every_pairing_broke(lab, how):
    async with lab() as it:
        await it.ready()
        assert "broken" not in it.audit("start")[0]["detail"]  # the first key of a PC is no damage
        path = it.core.store.folder / "root_key.pem"
        path.unlink() if how == "gone" else path.write_text("rubbish" if how == "rubbish" else P384)
        await it.again()
        assert path.with_name("root_key.pem.broken").exists() == (how != "gone")  # kept for a look
        assert it.audit("start")[-1]["detail"]["broken"] == "root_key"
        await it.settle(lambda: any("damaged (root_key)" in text for text in it.telegram.texts()))
        await it.again()
        assert "broken" not in it.audit("start")[-1]["detail"]
