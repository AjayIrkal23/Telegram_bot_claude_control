"""Several things at the same moment: more tries than a device has, a device that is removed while its PIN is checked,
two new PINs, a window too many."""

import asyncio

import pytest

from vpc.common.protocol import VpcError
from vpc.root.auth import pin as module
from vpc.root.auth import sessions
from vpc.tests.fixtures.rootdevices import PIN  # noqa: F401
from vpc.tests.fixtures.rootlab import browser, lab, refused, scenario, telegram  # noqa: F401


def counted(monkeypatch) -> list:
    """Every PIN that is really compared."""
    seen, real = [], module.matches
    monkeypatch.setattr(module, "matches", lambda entry, pin: seen.append(pin) or real(entry, pin))
    return seen


@scenario
async def test_after_the_tenth_wrong_pin_nothing_that_was_sent_along_is_checked(lab, monkeypatch):
    """The device is gone then. The right PIN among the rest must not answer otherwise than a wrong one."""
    async with lab() as it:
        phone = await it.ready()
        seen = counted(monkeypatch)
        for _ in range(5):
            with pytest.raises(VpcError):
                await phone.unlock(pin="999111")
        it.pass_time(901)
        await phone.auth()
        pins = [f"99922{n}" for n in range(8)] + [PIN, "999333"]
        tries = [it.op("unlock", sid=phone.sid, seal=phone.seal(pin=pin)) for pin in pins]
        found = await asyncio.gather(*tries, return_exceptions=True)
        assert len(seen) == 10 and PIN not in seen
        assert [error.code for error in found[:5]] == ["wrong_pin"] * 4 + ["locked_out"]
        assert len({(error.code, error.msg) for error in found[5:]}) == 1
        assert it.core.store.state["wrong"] == {}
        assert [line["detail"]["count"] for line in it.audit("unlock_fail") if "count" in line["detail"]] == [*range(1, 11)]


@pytest.mark.parametrize("pin", [PIN, "999111"])
@scenario
async def test_removed_while_its_pin_was_checked_it_hears_nothing_of_the_pin(lab, monkeypatch, capfd, pin):
    async with lab() as it:
        phone = await it.ready()
        loop, real = asyncio.get_running_loop(), module.matches

        def matches(entry, given):
            asyncio.run_coroutine_threadsafe(it.admin("remove", root=False, device=phone.device), loop).result(5)
            return real(entry, given)

        monkeypatch.setattr(module, "matches", matches)
        await refused(phone.unlock(pin=pin), "not_found")
        assert it.core.store.state["wrong"] == {} and "error KeyError" not in capfd.readouterr().err


@scenario
async def test_of_two_new_pins_at_once_only_one_is_called_done(lab):
    """The other one was proved with a PIN that no longer holds: whoever knows the old one must not win over the new."""
    async with lab() as it:
        one, two = await it.ready("one"), await it.ready("two")
        found = await asyncio.gather(
            one.act("auth.pin.change", seal=one.seal(pin=PIN, new_pin="from-one-1")),
            two.act("auth.pin.change", seal=two.seal(pin=PIN, new_pin="from-two-2")),
            return_exceptions=True,
        )
        assert [getattr(answer, "code", "done") for answer in found] == ["done", "refused"]
        assert module.matches(it.core.pins._entry, "from-one-1")


@scenario
async def test_a_window_too_many_ends_the_oldest_and_says_so(lab):
    """Else that window goes on asking for a PIN that it cannot use any more."""
    async with lab() as it:
        phone = await it.ready()
        oldest = phone.sid
        it.events.clear()
        for _ in range(sessions.PER_DEVICE - 1):
            await phone.auth()
        assert it.events == [] and (await it.op("check", sid=oldest))["unlocked"]
        await phone.auth()
        assert it.events == [{"event": "locked", "sid": oldest, "reason": "revoked"}]
        await refused(it.op("check", sid=oldest), "locked")
        assert (await it.op("check", sid=phone.sid))["unlocked"]  # the device itself stays open
