"""Connecting a browser by number: both sides show the same one, a stranger gets few tries and one message."""

import os

from vpc.common.protocol import VpcError
from vpc.tests.fixtures.rootlab import b64u, browser, lab, refused, scenario, telegram  # noqa: F401
from vpc.tests.fixtures.rootparts import Asking, approve  # noqa: F401


@scenario
async def test_a_browser_gets_in_with_the_number_that_it_shows(lab):
    async with lab() as it:
        phone = await it.ready()
        new = await Asking(it).ask()
        assert set(new.offer) == {"req", "root_pub", "nonce_p"} and set(new.wait) == {"req", "expires"}
        assert len(new.number) == 9 and new.number[4] == " "
        await refused(new.phone.auth(), "unknown_device")
        it.pass_time(180)  # he needs three minutes to find his phone
        phone.sid = (await phone.auth())["sid"]
        await approve(phone, new.number)
        assert it.events[-1] == {
            "event": "web_result",
            "req": new.offer["req"],
            "approved": True,
            "device": it.browser("device", name="new"),
        }
        got = await new.phone.auth(nonce=new.nonce)  # the nonce of its `hello` is still good
        assert got["unlocked_until"] and got["device"]["label"] == "Chrome on Windows"
        assert got["device"]["phone"] is False and got["device"]["door"] == "web"
        rows = (await it.admin("devices", root=False))["rows"]
        assert rows[0]["browser"] == "Chrome on Windows" and rows[1]["browser"] is None


@scenario
async def test_an_android_browser_is_a_phone(lab):
    async with lab() as it:
        phone = await it.ready()
        new = await Asking(it, system="android").ask()
        await approve(phone, new.number.replace(" ", ""))
        assert (await new.phone.auth(nonce=new.nonce))["device"]["phone"] is True


@scenario
async def test_a_number_that_fits_no_request_counts_and_the_third_stops_the_asking(lab):
    async with lab() as it:
        phone = await it.ready()
        old = await it.ready("old", tg=False, platform="browser")
        new = await Asking(it).ask()
        wrong = f"{(int(new.number.replace(' ', '')) + 1) % 10**8:08d}"
        await refused(approve(phone, "123"), "bad_args")
        await refused(approve(phone, new.number, pin="999111"), "wrong_pin")
        await refused(phone.act("vpc.web.approve", {"number": new.number}, seal=phone.seal()), "need_pin")
        for _ in range(3):
            await refused(approve(phone, wrong), "not_found")
        await refused(approve(phone, new.number), "not_found")  # whoever waited was sent away
        await refused(Asking(it, "third").begin(), "door_closed")
        await it.again()
        await phone.auth()
        await phone.unlock()
        await refused(Asking(it, "third").begin(), "door_closed")  # a restart does not help
        assert (await phone.act("vpc.web.door", {"open": True}))["result"]["asking"] is False
        await refused(Asking(it, "third").begin(), "door_closed")  # opening the door does not shorten the hour
        assert (await old.auth())["sid"]  # who is connected gets in as always
        it.pass_time(3601)
        await phone.auth()
        await phone.unlock()
        await phone.act("vpc.web.door", {"open": True})
        await Asking(it, "third").ask()


@scenario
async def test_the_commitment_and_the_one_try(lab):
    async with lab() as it:
        new = await Asking(it).begin()
        await refused(new.reveal(n_b=b64u(os.urandom(32))), "refused")
        await refused(new.reveal(), "not_found")
        new = await Asking(it, "x").begin()
        await refused(new.reveal(nonce=(await it.op("nonce"))["nonce"]), "not_found")
        await refused(new.reveal(browser="<b>x</b>"), "bad_args")
        await refused(new.reveal(), "not_found")
        assert it.telegram.calls == []


@scenario
async def test_twenty_in_ten_minutes_ten_at_once_a_hundred_a_day(lab):
    async with lab() as it:
        phone = await it.ready()

        def begin(name: str):
            """From where he has logged in; what strangers get of it: test_root_core_strangers."""
            new = Asking(it, name)
            new.phone.addr = phone.addr
            return new.begin()

        for number in range(10):
            await begin(f"a{number}")
        await refused(begin("a11"), "busy")
        it.pass_time(301)
        for number in range(10):
            await begin(f"b{number}")
        it.pass_time(295)
        await it.again()
        await refused(begin("c"), "busy")  # twenty in ten minutes, also after a restart
        done = 20
        while done < 100:
            it.pass_time(601)
            for number in range(10):
                await begin(f"d{number}")
            done += 10
        it.pass_time(601)
        await refused(begin("e"), "busy")
        it.pass_time(86400)
        await begin("e")


@scenario
async def test_a_thousand_requests_are_one_question_and_then_silence(lab):
    async with lab() as it:
        phone = await it.ready()
        it.telegram.calls.clear()
        asked = 0
        for number in range(1000):
            new = Asking(it, f"n{number % 40}", page="mercy")
            new.phone.addr = f"198.51.100.{number % 250}:{number}"
            try:
                await new.ask()
                asked += 1
            except VpcError as error:
                assert error.code in ("busy", "door_closed")
        assert asked == 8
        await it.settle(lambda: len(it.telegram.calls) >= 8)
        assert [name for name, _ in it.telegram.calls] == ["sendMessage"] + ["editMessageText"] * 7
        question = it.telegram.calls[0][1]
        assert question["text"].startswith(
            "<b>mercy</b>\nA browser wants to control mercy: Chrome on Windows, not the same network as your phone, "
        )
        check, deny = question["reply_markup"]["inline_keyboard"][0]
        assert check == {"text": "Check", "web_app": {"url": "https://pc.docketrun.in/tg/?pc=mercy&view=approve"}}
        assert deny["callback_data"].startswith("vpc:deny:mercy:") and len(deny["callback_data"]) <= 64
        assert question["protect_content"] is True and question["parse_mode"] == "HTML"
        assert not it.audit("web_approve") and list(it.core.devices.all) == [phone.device]
        for minutes in (6, 12):  # nobody answers, twice
            it.pass_time(600)
            it.core.web.sweep()
            if minutes == 6:
                await Asking(it, "again").ask()
        await refused(Asking(it, "last").begin(), "door_closed")
        await it.again()
        await refused(Asking(it, "last").begin(), "door_closed")
        await phone.auth()
        await phone.unlock()
        assert (await phone.act("vpc.web.door", {"open": True}))["result"] == {"asking": True, "until": None}
        await Asking(it, "his").ask()
        it.pass_time(601)
        await refused(Asking(it, "last").begin(), "door_closed")  # ten minutes, not longer


@scenario
async def test_browser_after_browser_does_not_keep_the_question_open(lab):
    """Each asks before the one before has run out, so there is always one that waits."""
    async with lab() as it:
        await it.ready()
        for number in range(20):
            it.pass_time(120)
            it.core.web.sweep()
            try:
                await Asking(it, f"n{number}").ask()
            except VpcError as error:
                assert error.code == "door_closed" and number <= 6
                return
        raise AssertionError("they could ask for ever")


@scenario
async def test_the_question_names_the_page_on_which_the_browser_asks(lab):
    async with lab(shared=True) as it:
        phone = await it.ready()
        new = Asking(it, page="girni")
        new.phone.addr = phone.addr
        await new.ask()
        await it.settle(lambda: any("A browser wants" in t for t in it.telegram.texts()))
        question = it.telegram.calls[-1][1]
        assert (
            question["reply_markup"]["inline_keyboard"][0][0]["web_app"]["url"]
            == "https://pc-girni.docketrun.in/tg/?pc=girni&view=approve"
        )
        assert ", same network as your phone, " in question["text"]


@scenario
async def test_not_me_sends_the_browser_away_and_stops_the_asking(lab):
    async with lab() as it:
        await it.ready()
        new = await Asking(it).ask()
        assert await it.admin("deny_web", root=False, req=new.offer["req"]) is True
        assert {"event": "web_result", "req": new.offer["req"], "approved": False, "device": None} in it.events
        await refused(Asking(it, "two").begin(), "door_closed")
        assert it.audit("web_deny")


@scenario
async def test_a_reload_goes_on_with_the_same_request(lab):
    async with lab() as it:
        phone = await it.ready()
        new = await Asking(it).ask()

        async def resume(name: str = "new", req: str = new.offer["req"]) -> dict:
            new.nonce = (await it.op("nonce"))["nonce"]
            sig = it.browser("resume", name=name, host=it.host, nonce=new.nonce, req=req)
            return await it.op("web_resume", nonce=new.nonce, req=req, sig=sig, **new.phone._who())

        await refused(resume("somebody"), "not_found")
        assert await resume() == new.wait
        it.pass_time(100)
        await phone.auth()
        await approve(phone, new.number)
        assert await resume() == {"req": new.offer["req"], "approved": True, "device": it.browser("device", name="new")}
        await new.phone.auth(nonce=new.nonce)
