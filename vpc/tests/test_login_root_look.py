"""What a browser that signed in may do, and how it gets control (contracts 25.4, 25.5, 6.2): everything that LOOK_ONLY
does not name is refused to it; the first control comes from the phone, or from the PIN when he chose that; "Not me",
a new password, "off" and "Sign out" throw browsers out; a body signed before a lock opens nothing later."""
from vpc.common import registry
from vpc.common.protocol import VpcError
from vpc.tests.fixtures.rootdevices import PIN
from vpc.tests.fixtures.rootlab import browser, lab, refused, scenario, telegram  # noqa: F401
from vpc.tests.fixtures.rootlogin import PASSWORD, USER, WRONG, browser_of, sign_in, signed_in, with_login
from vpc.tests.fixtures.rootparts import Asking, approve


async def letting_in(it, phone, name: str = "web"):
    """The number of 5.3 for the same key: the phone confirms the browser that signed in."""
    asking = await Asking(it, name).ask()
    await approve(phone, asking.number)
    await asking.phone.auth(nonce=asking.nonce)
    return asking.phone


@scenario
async def test_a_browser_that_may_only_look_is_refused_everything_else(lab):
    async with lab() as it:
        await with_login(it)
        web = await signed_in(it)
        session = it.core.sessions.get(web.sid)
        allowed = set()
        for act, entry in registry.load().items():
            try:
                it.core.signed._may(session, act, registry.level_for(act, False), session.epoch)
            except VpcError as error:
                if error.code != "need_phone":
                    allowed.add(act)                    # refused for another reason: it got past the first gate
            else:
                allowed.add(act)
        assert allowed == registry.LOOK_ONLY            # a new action is refused until somebody puts it there
        for act, args in (("vpc.lock_all", {}), ("auth.pin.set", {}), ("vpc.devices.remove_browsers", {})):
            await refused(web.act(act, args), "need_phone")
        await refused(web.unlock(), "need_phone")
        await refused(it.op("bio_enroll", sid=web.sid, seal=web.seal(pin=PIN)), "need_phone")
        passkey = {"cred_id": "a", "spki": "a", "alg": -7, "client_data": "a", "auth_data": "a"}
        await refused(web.act("passkey_register", passkey), "need_phone")
        assert it.core.sessions.until(web.device) is None


@scenario
async def test_the_first_control_comes_from_the_phone_and_keeps_the_login(lab):
    async with lab() as it:
        phone = await with_login(it)
        web = await signed_in(it)
        control = await letting_in(it, phone)
        entry = it.core.devices.all[web.device]
        assert control.device == web.device and entry["control"] is True and entry["login"]["round"] == 1
        await control.act("vpc.devices.rename", {"device": web.device, "label": "Work computer"})
        assert (await it.op("check", sid=control.sid))["login"] is True


@scenario
async def test_only_a_phone_lets_a_browser_in(lab):
    async with lab() as it:
        phone = await with_login(it)
        await signed_in(it)
        first = await letting_in(it, phone)
        second = await Asking(it, "second").ask()
        await refused(approve(first, second.number), "refused")


@scenario
async def test_with_control_by_pin_the_pin_of_a_new_browser_gives_it_at_once(lab):
    async with lab() as it:
        phone = await with_login(it)
        web = await signed_in(it)
        assert (await it.op("check", sid=web.sid))["first"] == "phone"
        await phone.act("vpc.login.control", {"way": "pin"}, phone.seal(pin=PIN))        # his choice, on the phone
        assert (await it.op("check", sid=web.sid))["first"] == "pin"
        await web.unlock()
        assert it.core.devices.all[web.device]["control"] is True
        await web.act("vpc.devices.rename", {"device": web.device, "label": "mine"})


@scenario
async def test_a_login_that_ran_out_gives_no_control_by_the_pin_alone(lab):
    """25.2: a browser without control whose look is over shows the login, so the name and password come first."""
    async with lab() as it:
        await with_login(it, control="pin")
        web = await signed_in(it)
        it.pass_time(31 * 86400)
        assert (await web.auth())["look_until"] is None
        await refused(web.unlock(), "need_phone")
        assert it.core.devices.all[web.device]["control"] is False
        await sign_in(it, web)
        await web.auth()
        await web.unlock()


@scenario
async def test_three_wrong_first_pins_put_a_browser_out_and_six_a_day_are_enough(lab):
    async with lab() as it:
        await with_login(it, control="pin")
        for name, addr in (("one", "192.0.2.1"), ("two", "192.0.2.2")):
            web = await signed_in(it, name, addr)
            left = [(await refused(web.unlock(pin="999999999"), "wrong_pin")).extra["tries_left"] for _ in range(2)]
            assert left == [2, 1]
            await refused(web.unlock(pin="999999999"), "locked_out")
            await it.settle(lambda: web.device not in it.core.devices.all)
        third = await signed_in(it, "three", "192.0.2.3")
        await refused(third.unlock(pin="999999999"), "need_phone")        # six a day from all of them
        assert it.core.store.state["wrong_pc"] == []                       # his own PIN is not switched off by them
        it.pass_time(86401)
        await third.unlock()


@scenario
async def test_a_browser_only_for_today_opens_no_door(lab):
    async with lab() as it:
        await with_login(it, control="pin")
        web = await signed_in(it, own=False)
        await web.unlock()
        for act, args in (("vpc.pair.code", {}), ("vpc.web.approve", {"number": "1234 5678"}),
                          ("vpc.login.off", {}), ("auth.pin.change", {})):
            error = await refused(web.act(act, args, seal=web.seal(pin=PIN)), "refused")
            assert "only signed in for today" in error.msg


@scenario
async def test_a_body_signed_before_a_lock_opens_nothing_after_the_next_unlock(lab):
    async with lab() as it:
        phone = await it.ready()
        held = phone.signed("vpc.devices.rename", {"device": phone.device, "label": "held back"})
        await it.admin("lock_all")
        await phone.unlock()
        await refused(it.op("act", **held), "locked")
        assert it.core.devices.all[phone.device]["label"] != "held back"
        await phone.act("vpc.devices.rename", {"device": phone.device, "label": "now"})


@scenario
async def test_not_me_shuts_the_password_and_throws_out_every_browser_of_it(lab):
    async with lab() as it:
        phone = await with_login(it)
        one, two = await signed_in(it, "one"), await signed_in(it, "two", "192.0.2.11")
        await letting_in(it, phone, "one")
        assert await it.admin("not_me", root=False, device=two.device, round=1) == {"done": "now"}
        await it.settle(lambda: list(it.core.devices.all) == [phone.device])    # also the one that has control
        await refused(sign_in(it, browser_of(it, "one")), "login_held")
        assert await it.admin("not_me", root=False, round=1) == {"done": "already"}
        await it.admin("login_set", user=USER, password=PASSWORD)              # only a new password helps
        assert await it.admin("not_me", root=False, round=1) == {"done": "old"}  # an old message shuts no new one
        await sign_in(it, browser_of(it, "one"))


@scenario
async def test_a_new_password_ends_the_other_browsers_and_keeps_the_one_that_set_it(lab):
    async with lab() as it:
        phone = await with_login(it, control="pin")
        mine, other = await signed_in(it, "mine"), await signed_in(it, "other", "192.0.2.11")
        await mine.unlock()
        secret = {"user": USER, "password": WRONG}
        await mine.act("vpc.login.set", {}, seal=mine.seal(pin=PIN, secret=secret))
        await it.settle(lambda: other.device not in it.core.devices.all)
        assert mine.device in it.core.devices.all and it.core.devices.all[mine.device]["login"]["round"] == 2
        assert (await phone.act("vpc.login.get", {}))["result"]["set"] is True
        await refused(sign_in(it, browser_of(it, "old", "192.0.2.12")), "wrong_login")
        await mine.act("vpc.login.off", {})
        entry = it.core.devices.all[mine.device]                                 # it keeps its control, not the login
        assert entry["login"] is None and entry["control"] is True


@scenario
async def test_sign_out_takes_this_browser_and_everywhere_every_browser_of_the_password(lab):
    async with lab() as it:
        phone = await with_login(it)
        one, two = await signed_in(it, "one"), await signed_in(it, "two", "192.0.2.11")
        await one.act("auth.signout", {})
        await it.settle(lambda: one.device not in it.core.devices.all)
        assert two.device in it.core.devices.all
        await phone.act("auth.signout", {"everywhere": True})
        await it.settle(lambda: list(it.core.devices.all) == [phone.device])    # his phone stays connected


@scenario
async def test_a_look_that_ends_without_a_page_is_told_once_and_again_after_the_next_page(lab):
    async with lab() as it:
        await with_login(it, control="pin")
        web = await signed_in(it)
        await web.unlock()                                  # the PIN is its first control
        await it.op("end", sid=web.sid)
        shut = {"event": "revoked", "device": web.device}
        it.events.clear()
        it.pass_time(31 * 86400)
        it.core.sessions.sweep()
        it.core.sessions.sweep()
        assert it.events.count(shut) == 1
        await web.auth()
        await web.unlock()                                  # this page may be given upload addresses anew
        await it.op("end", sid=web.sid)
        it.events.clear()
        it.pass_time(it.core.config.switches["idle_minutes"] * 60 + 5)
        it.core.sessions.sweep()
        assert it.events.count(shut) == 1


@scenario
async def test_a_page_that_comes_before_the_next_sweep_does_not_keep_the_addresses(lab):
    async with lab() as it:
        await with_login(it)
        web = await signed_in(it)
        await it.op("end", sid=web.sid)
        it.events.clear()
        it.pass_time(31 * 86400)
        await web.auth()                                    # no sweep has run since the look ended
        assert {"event": "revoked", "device": web.device} in it.events


@scenario
async def test_the_look_ends_after_thirty_days_without_use(lab):
    async with lab() as it:
        phone = await with_login(it)
        web = await signed_in(it)
        it.pass_time(20 * 86400)
        await web.auth()                                                         # used: thirty days anew
        it.pass_time(20 * 86400)
        it.core.sessions.sweep()
        assert not [e for e in it.events if e.get("event") == "locked" and e.get("reason") == "login"]
        it.pass_time(11 * 86400)
        it.core.sessions.sweep()
        assert {"event": "locked", "sid": web.sid, "reason": "login"} in it.events
        assert (await web.auth())["look_until"] is None
        await phone.auth()
