"""The PIN: how often one may be wrong, and what survives a restart, a cut write or a full disk."""

import asyncio
import hashlib
import time

import pytest

from vpc.common.protocol import VpcError
from vpc.root import store
from vpc.root.auth import pin as module
from vpc.tests.fixtures.rootdevices import PIN  # noqa: F401
from vpc.tests.fixtures.rootlab import SHIPPED_N, browser, lab, refused, scenario, telegram  # noqa: F401
from vpc.tests.fixtures.rootparts import phone_seal, record  # noqa: F401


@pytest.mark.parametrize("bad", ["12345", "1" * 6, "123456", "654321", "abcdef", "x" * 33, "12\n456", "", None, 482913])
def test_a_bad_pin_is_refused(bad):
    with pytest.raises(VpcError):
        module.rules(bad)


def test_the_format_is_the_one_of_the_pin_that_he_chose():
    """contracts 7, so that the file that the installer moves works as it is."""
    salt = bytes(range(16))
    his = {
        "kdf": "scrypt",
        "n": 131072,
        "r": 8,
        "p": 1,
        "salt": salt.hex(),
        "hash": hashlib.scrypt(PIN.encode(), salt=salt, n=131072, r=8, p=1, dklen=32, maxmem=2**28).hex(),
    }
    assert module.matches(his, PIN) and not module.matches(his, PIN + "0")
    assert set(module.make(PIN)) == set(his) and SHIPPED_N == 131072
    for broken in (
        {},
        {**his, "hash": ""},
        {**his, "hash": "zz" * 32},
        {**his, "n": 3},
        {**his, "n": "131072"},
        {**his, "salt": ""},
        {**his, "kdf": "none"},
        {k: v for k, v in his.items() if k != "hash"},
        {**his, "n": 131071},  # these two look whole, and scrypt itself refuses them
        {**his, "r": 2**20},
    ):
        assert not module.matches(broken, PIN)
    for weak in ({"n": 4096}, {"salt": "00" * 8}):  # the right PIN, but too cheap to guess
        cost = {**his, **weak}
        found = hashlib.scrypt(PIN.encode(), salt=bytes.fromhex(cost["salt"]), n=cost["n"], r=8, p=1, dklen=32, maxmem=2**28)
        assert not module.matches({**cost, "hash": found.hex()}, PIN)


def counted(monkeypatch) -> list:
    """Every check that really compares."""
    seen, real = [], module.matches

    def matches(entry, pin):
        seen.append(pin)
        return real(entry, pin)

    monkeypatch.setattr(module, "matches", matches)
    return seen


@scenario
async def test_twenty_wrong_pins_at_once_are_five_tries(lab, monkeypatch):
    async with lab() as it:
        phone = await it.ready()
        seen = counted(monkeypatch)
        tries = [it.op("unlock", sid=phone.sid, seal=phone.seal(pin=f"99999{n}")) for n in range(10, 30)]
        found = await asyncio.gather(*tries, return_exceptions=True)
        assert len(seen) == 5
        assert [e.code for e in found] == ["wrong_pin"] * 4 + ["locked_out"] * 16
        assert [e.extra["tries_left"] for e in found[:4]] == [4, 3, 2, 1]
        assert abs(found[-1].extra["until"] - it.core.clock.wall() - 900) < 5
        await refused(phone.unlock(), "locked_out")  # the right one has to wait too
        assert len(seen) == 5
        await it.again()
        await phone.auth()
        await refused(phone.unlock(), "locked_out")  # a restart does not help
        it.pass_time(901)
        await phone.unlock()
        assert it.core.store.state["wrong"] == {} and it.core.store.state["wrong_pc"] == []


@scenario
async def test_a_try_is_on_the_disk_before_it_is_checked(lab, monkeypatch):
    async with lab() as it:
        phone = await it.ready()
        on_disk = []
        monkeypatch.setattr(
            module,
            "matches",
            lambda *_: on_disk.append(store.read(it.core.store.path("state"))["wrong"][phone.device]["count"]) or False,
        )
        for _ in range(3):
            await refused(phone.unlock(pin="999111"), "wrong_pin")
        assert on_disk == [1, 2, 3]


@scenario
async def test_killed_during_the_check_the_try_still_counts(lab, monkeypatch):
    async with lab() as it:
        phone = await it.ready()

        def killed(*_):
            raise KeyboardInterrupt

        for _ in range(5):
            monkeypatch.setattr(module, "matches", killed)
            with pytest.raises(BaseException):  # noqa: B017 - as if the process ended here
                it.core.pins._count(phone.device)
                killed()
            monkeypatch.undo()
            await it.again()
            await phone.auth()
        await refused(phone.unlock(), "locked_out")


@scenario
async def test_ten_wrong_pins_remove_the_device(lab):
    async with lab() as it:
        phone, other = await it.ready(), await it.ready("other")
        for number in range(1, 11):
            error = await refused(phone.unlock(pin="999111"), "locked_out" if number in (5, 10) else "wrong_pin")
            if number == 5:
                it.pass_time(901)
                await phone.auth()
        assert "removed" in error.msg
        assert phone.device not in it.core.devices.all and other.device in it.core.devices.all
        assert it.events[-1] == {"event": "locked", "sid": phone.sid, "reason": "revoked"}
        await refused(phone.auth(), "revoked")
        assert it.audit("remove")[0]["detail"]["label"] == "phone"


@scenario
async def test_twenty_wrong_pins_on_a_pc_switch_pin_and_fingerprint_off(lab, monkeypatch):
    async with lab() as it:
        phones = [await it.ready(f"p{n}") for n in range(5)]
        good = await it.ready("good")
        token = good.reply((await it.op("bio_enroll", sid=good.sid, seal=phone_seal(good, pin=PIN)))["reply"])["bio"]
        monkeypatch.setattr(module, "matches", lambda entry, pin: pin == PIN)
        for phone in phones:
            await good.unlock()  # his own right PIN does not wash them away
            for _ in range(4):
                with pytest.raises(VpcError):
                    await phone.unlock(pin="999111")
        assert (await refused(good.unlock(), "locked_out")).extra == {"until": None}
        await refused(good.unlock(bio=token), "locked_out")
        it.pass_time(30 * 3600)
        await it.again()
        assert (await good.auth())["methods"] == []
        await refused(good.unlock(), "locked_out")  # time alone does not end it
        monkeypatch.undo()
        await it.admin("pin", new_pin="new-pin-7")
        await good.unlock(pin="new-pin-7")


@scenario
async def test_a_right_pin_forgets_only_what_its_own_device_had_wrong(lab):
    async with lab() as it:
        one, two = await it.ready("one"), await it.ready("two")
        for phone in (one, two):
            for _ in range(3):
                await refused(phone.unlock(pin="999111"), "wrong_pin")
        await one.unlock()
        assert (await refused(two.unlock(pin="999111"), "wrong_pin")).extra == {"tries_left": 1}
        assert (await refused(one.unlock(pin="999111"), "wrong_pin")).extra == {"tries_left": 4}


@scenario
async def test_a_pc_without_a_pin_only_looks_until_a_paired_device_sets_one(lab):
    async with lab(shared=True) as it:
        phone, other = it.phone(), it.phone("other")
        for device in (phone, other):
            await device.pair()
            assert (await device.auth())["methods"] == []
        await refused(phone.unlock(), "need_pin_setup")
        await refused(phone.act("vpc.off"), "need_pin_setup")
        looked = record(it, "push.get")
        await phone.act("push.get")  # looking needs none
        assert looked
        await refused(phone.act("vpc.audit", {"limit": 5}), "need_pin_setup")  # who did what is not for everybody
        await refused(phone.act("auth.pin.set", seal=phone.seal(new_pin="111111")), "bad_args")
        both = await asyncio.gather(
            phone.act("auth.pin.set", seal=phone.seal(new_pin="first-1")),
            other.act("auth.pin.set", seal=other.seal(new_pin="other-2")),
            return_exceptions=True,
        )
        assert both[0] == {"result": None} and both[1].code == "refused"
        await phone.unlock(pin="first-1")


@pytest.mark.parametrize("text", ["", "{", '{"kdf": "scrypt"}', "[]"])
@scenario
async def test_a_broken_or_lost_pin_file_is_never_no_pin(lab, text):
    """Otherwise any paired device could choose the PIN of the PC."""
    async with lab() as it:
        phone = await it.ready()
        path = it.core.store.path("pin")
        for change in (lambda: path.write_text(text), path.unlink):
            change()
            await it.again()
            assert (await it.op("hello"))["pin_set"] is True
            await phone.auth()
            await refused(phone.act("auth.pin.set", seal=phone.seal(new_pin="mine-now")), "refused")
            for _ in range(12):  # nothing can match, so the right PIN is not counted as wrong and costs nobody his phone
                error = await refused(phone.unlock(), "locked_out")
            assert "sudo vpc pin" in error.msg and error.extra == {"until": None}
            assert it.core.store.state["wrong"] == {} and phone.device in it.core.devices.all
            assert it.audit("start")[-1]["detail"]["broken"] == "pin"
            await it.settle(lambda: any("damaged (pin)" in said for said in it.telegram.texts()))
            it.telegram.calls.clear()
        await it.admin("pin", new_pin=PIN)  # and root at the PC repairs it
        await phone.unlock()


@scenario
async def test_a_pin_file_that_was_broken_from_the_start_is_no_missing_pin_either(lab):
    it = lab()
    (it.folder / "state").mkdir()
    (it.folder / "state" / "pin.json").write_text("{")
    async with it:
        assert (await it.op("hello"))["pin_set"] is True
        phone = it.phone()
        await phone.pair()
        await phone.auth()
        await refused(phone.act("auth.pin.set", seal=phone.seal(new_pin="mine-now")), "refused")


@scenario
async def test_one_check_runs_at_a_time(lab, monkeypatch):
    """Each takes 128 MiB; and what is right or wrong is written down before the next one looks."""
    async with lab() as it:
        phones, running = [await it.ready(f"p{n}") for n in range(4)], []

        def slow(*_):
            running.append(1)
            time.sleep(0.05)
            return len(running) == running.pop()

        monkeypatch.setattr(module, "matches", slow)
        await asyncio.gather(*(phone.unlock() for phone in phones))
