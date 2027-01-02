"""A new passkey asks for the PIN (contracts 6.2, 7): it opens the browser alone later and proves dangerous actions, so a
browser that somebody finds unlocked must not be able to add one."""
import asyncio

import pytest

from vpc.root.auth import pin as module
from vpc.tests.fixtures.rootdevices import PIN
from vpc.tests.fixtures.rootlab import browser, lab, refused, scenario, telegram  # noqa: F401
from vpc.tests.test_root_core_passkey import make, show


async def made(phone, name: str = "") -> dict:
    """What the authenticator answers to a new question."""
    asked = await phone.lab.op("passkey_options", sid=phone.sid)
    return phone.lab.browser("passkey_create", name=name or phone.name, challenge=asked["challenge"], origin=phone.origin,
                             rp=asked["rp_id"])


def lines(it) -> list:
    return [(line["ev"], line["detail"]) for line in it.audit("act", "act_fail")]


@scenario
async def test_an_unlocked_browser_adds_no_passkey_without_the_pin(lab):
    async with lab() as it:
        pc = await it.ready("pc", tg=False, platform="browser")
        await refused(pc.act("passkey_register", await made(pc)), "need_pin")
        await refused(pc.act("passkey_register", await made(pc), seal=pc.seal()), "need_pin")
        await refused(pc.act("passkey_register", await made(pc), seal=pc.seal(passkey={})), "need_pin")
        assert lines(it) == []                      # a question, no refusal
        wrong = await refused(pc.act("passkey_register", await made(pc), seal=pc.seal(pin="999111")), "wrong_pin")
        assert wrong.extra == {"tries_left": 4}     # it counts as every other wrong PIN
        assert it.core.store.devices["passkeys"] == {} and (await pc.auth())["methods"] == ["pin"]


@scenario
async def test_with_the_pin_it_is_added_and_both_leave_a_line(lab):
    async with lab() as it:
        pc = await it.ready("pc", tg=False, platform="browser")
        await refused(pc.act("passkey_register", await made(pc), seal=pc.seal(pin="999111")), "wrong_pin")
        assert await pc.act("passkey_register", await made(pc), seal=pc.seal(pin=PIN)) == {"result": True}
        assert lines(it) == [("act_fail", {"act": "passkey_register", "args": {}, "code": "wrong_pin"}),
                             ("act", {"act": "passkey_register", "args": {}})]
        await pc.act("auth.lock")
        assert (await show(pc))["unlocked_until"]


@scenario
async def test_a_browser_that_its_passkey_opened_adds_a_second_one_with_the_pin(lab):
    """`prove` would refuse the PIN of a browser that has a passkey."""
    async with lab() as it:
        pc = await it.ready("pc", tg=False, platform="browser")
        await make(pc)
        await pc.act("auth.lock")
        await show(pc)
        await refused(pc.act("passkey_register", await made(pc, "second")), "need_pin")
        await make(pc, "second")
        assert len(it.core.store.devices["passkeys"]) == 2
        await pc.act("auth.lock")
        assert (await show(pc, "second"))["unlocked_until"]


@scenario
async def test_a_seal_that_was_used_adds_nothing_a_second_time(lab):
    async with lab() as it:
        pc = await it.ready("pc", tg=False, platform="browser")
        seal = pc.seal(pin=PIN)
        await pc.act("passkey_register", await made(pc), seal=seal)
        await refused(pc.act("passkey_register", await made(pc, "second"), seal=seal), "bad_args")
        assert len(it.core.store.devices["passkeys"]) == 1


@scenario
async def test_the_other_window_of_the_browser_hears_that_the_passkey_comes_first(lab):
    """It was told `pin` when it connected, so without the ways in it would show him nothing but the keypad."""
    async with lab() as it:
        first = await it.ready("pc", tg=False, platform="browser")
        second = it.phone("pc", tg=False, platform="browser")
        assert (await second.auth())["methods"] == ["pin"]
        await make(first)
        action = second.act("pkg.apt.remove", {"names": ["cowsay"]}, seal=second.seal(pin=PIN))
        assert (await refused(action, "refused")).extra == {"methods": ["passkey"]}
        await first.act("auth.lock")
        assert (await refused(second.unlock(), "refused")).extra == {"methods": ["passkey"]}
        assert (await show(second))["unlocked_until"]


@pytest.mark.parametrize("cmd", ["lock_all", "remove"])
@scenario
async def test_locked_or_removed_while_the_pin_was_checked_it_adds_none(lab, monkeypatch, cmd):
    async with lab() as it:
        pc = await it.ready("pc", tg=False, platform="browser")
        answer, seal = await made(pc), pc.seal(pin=PIN)
        loop, real = asyncio.get_running_loop(), module.matches

        def matches(entry, given):
            more = {"device": pc.device} if cmd == "remove" else {}
            asyncio.run_coroutine_threadsafe(it.admin(cmd, root=False, **more), loop).result(5)
            return real(entry, given)

        monkeypatch.setattr(module, "matches", matches)
        await refused(pc.act("passkey_register", answer, seal=seal), "not_found" if cmd == "remove" else "locked")
        assert it.core.store.devices["passkeys"] == {}
