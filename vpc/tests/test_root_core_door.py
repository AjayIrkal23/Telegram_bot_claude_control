"""The door for browsers: closed by him, only for today, how many and how long, and strange names."""

import json

import pytest

from vpc.common.protocol import VpcError
from vpc.root.auth import web
from vpc.tests.fixtures.rootdevices import OWNER  # noqa: F401
from vpc.tests.fixtures.rootlab import browser, lab, refused, scenario, telegram  # noqa: F401
from vpc.tests.fixtures.rootparts import Asking, approve  # noqa: F401


@scenario
async def test_he_closes_the_door_and_every_browser_is_out(lab):
    async with lab() as it:
        phone, pc = await it.ready(), await it.ready("pc", tg=False, platform="browser")
        waiting = await Asking(it).ask()
        await phone.act("vpc.web.door", {"open": False})
        assert {"event": "locked", "sid": pc.sid, "reason": "revoked"} in it.events
        await refused(it.op("check", sid=pc.sid), "locked")
        await refused(pc.auth(), "door_closed")
        await refused(Asking(it, "two").begin(), "door_closed")
        await refused(it.phone("three", tg=False).pair(), "door_closed")
        await refused(approve(phone, waiting.number), "not_found")
        assert (await it.admin("status"))["browser_door"] is False
        await it.again()
        await refused(pc.auth(), "door_closed")
        await phone.auth()  # Telegram's door stays open
        await phone.unlock()
        await phone.act("vpc.web.door", {"open": True})
        await pc.auth()


@scenario
async def test_the_chat_can_close_the_door_but_not_open_it(lab):
    async with lab() as it:
        assert await it.admin("close_door", root=False) is True
        assert (await it.admin("devices", root=False))["browser_door"] is False
        await refused(it.admin("open_door"), "unknown_action")
        assert it.audit("act")[0]["detail"] == {"act": "vpc.web.door", "args": {"open": False}}


@scenario
async def test_only_for_today_ends_with_the_session(lab):
    async with lab() as it:
        phone = await it.ready()
        for ending in ("end", "hours", "restart", "never came"):
            guest = await Asking(it, f"guest {ending}", own=False).ask()
            await approve(phone, guest.number)
            device = it.browser("device", name=f"guest {ending}")
            if ending != "never came":
                await guest.phone.auth(nonce=guest.nonce)
                await refused(
                    it.op(
                        "passkey_register",
                        sid=guest.phone.sid,
                        cred_id="A" * 22,
                        spki="AA",
                        alg=-7,
                        client_data="AA",
                        auth_data="AA",
                    ),
                    "refused",
                )
            if ending == "end":
                await it.op("end", sid=guest.phone.sid)
            elif ending == "restart":
                await it.again()
            else:
                it.pass_time(4 * 3600 + 1 if ending == "hours" else 301)
                it.core.devices.sweep()
            assert device not in it.core.devices.all, ending
            await phone.auth()
            await phone.unlock()


@scenario
async def test_browsers_end_after_ninety_days_without_use_and_ten_are_enough(lab):
    async with lab(switches={"max_browsers": 2}) as it:
        phone = await it.ready()
        one, two = [await it.ready(name, tg=False, platform="browser") for name in ("one", "two")]
        await refused(it.phone("three", tg=False).pair(), "refused")
        await refused(approve(phone, (await Asking(it).ask()).number), "refused")
        for _ in range(3):
            it.pass_time(40 * 86400)
            await one.auth()
        it.core.devices.sweep()
        assert one.device in it.core.devices.all and two.device not in it.core.devices.all
        await refused(two.auth(), "revoked")
        for _ in range(7):
            it.pass_time(40 * 86400)
            if one.device in it.core.devices.all:
                try:
                    await one.auth()
                except VpcError as error:
                    assert error.code == "revoked"
        assert one.device not in it.core.devices.all and phone.device in it.core.devices.all


def test_the_limits_are_those_of_the_contract():
    assert (web.LIFE, web.IN_TEN_MINUTES, web.A_DAY, web.AT_ONCE, web.WRONG_NUMBERS, web.HOUR) == (
        300,
        20,
        100,
        10,
        3,
        3600,
    )


@pytest.mark.parametrize("name", ["<b>x</b>", "a\nb\u202e", "é" * 80, "\x00", ""])
@scenario
async def test_a_strange_name_stays_text(lab, name):
    async with lab() as it:
        phone = it.phone()
        await phone.pair(name or " ")
        label = (await it.admin("devices"))["rows"][0]["label"]
        assert label and len(label) <= 40 and label.isprintable()
        await it.settle(lambda: it.telegram.calls)
        body = it.telegram.calls[0][1]
        assert (
            body["chat_id"] == OWNER
            and "<b>x" not in body["text"]
            and "\u202e" not in json.dumps(body, ensure_ascii=False)
        )
