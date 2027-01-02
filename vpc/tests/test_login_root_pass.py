"""The web login pass (contracts 25.3) between two PCs: the login PC signs it, the other one takes it for an hour of
looking. Whatever was altered, has run out, comes from another page or was taken back is refused."""
import os

import pytest

from vpc.common.protocol import b64u
from vpc.tests.fixtures.rootdevices import PIN
from vpc.tests.fixtures.rootlab import browser, lab, refused, scenario, telegram  # noqa: F401
from vpc.tests.fixtures.rootlogin import PASSWORD, USER, browser_of, sign_in, signed_in, with_login


async def two_pcs(home, other):
    """The login PC and a PC that takes its passes, each with his phone."""
    mine = await with_login(home)
    there = await other.ready()
    await there.act("vpc.login.trust", {"host": home.host, "key": home.core.passes.key, "on": True},
                    seal=there.seal(pin=PIN))
    await mine.act("vpc.login.show", {"host": other.host, "root_pub": b64u(other.core.key.public)})
    return mine, there


async def passed(home, other, web) -> str:
    return (await home.op("login_pass", sid=web.sid, host=other.host))["pass"]


async def visit(home, other, text: str, name: str = "web", pub: str | None = None):
    """The same browser at the other PC, on the page of the login PC."""
    made = browser_of(other, name)
    made.origin = f"https://{home.host}"
    await made.auth(pub=pub or home.browser("pub", name=name), **{"pass": text})
    return made


@scenario
async def test_a_pass_lets_a_browser_look_at_the_other_pc_for_an_hour(lab):
    async with lab() as home, lab(shared=True) as other:
        await two_pcs(home, other)
        web = await signed_in(home)
        given = await home.op("login_pass", sid=web.sid, host=other.host)
        assert given["root_pub"] == b64u(other.core.key.public) and given["until"] > other.core.clock.wall() + 3500
        there = await visit(home, other, given["pass"])
        entry = other.core.devices.all[there.device]
        assert entry["control"] is False and entry["login"]["only"] is True and entry["label"] == "Chrome on Linux"
        check = await other.op("check", sid=there.sid)
        assert (check["login"], check["first"], check["unlocked"]) == (True, "phone", False)
        assert 3500 < check["look_until"] - other.core.clock.wall() <= 3600
        await refused(there.unlock(), "need_phone")
        assert PASSWORD not in str(other.audit()) and USER not in str(other.audit())


@scenario
async def test_a_newer_pass_on_the_running_socket_renews_the_look(lab):
    async with lab() as home, lab(shared=True) as other:
        await two_pcs(home, other)
        web = await signed_in(home)
        there = await visit(home, other, await passed(home, other, web))
        first = (await other.op("check", sid=there.sid))["look_until"]
        home.pass_time(1800)
        other.pass_time(1800)
        answer = await other.op("pass", sid=there.sid, **{"pass": await passed(home, other, web)})
        assert answer["look_until"] >= first + 1700


@scenario
async def test_what_is_no_good_pass_is_refused_with_why(lab, monkeypatch):
    async with lab() as home, lab(shared=True) as other:
        mine, phone = await two_pcs(home, other)
        web = await signed_in(home)
        text = await passed(home, other, web)
        said, sig = text.split(".")
        for wrong in (f"{said}.{b64u(os.urandom(64))}", f"{said[:-4]}AAAA.{sig}", "x", "a.b", "é" * 100, "A" * 2048,
                      f"{b64u(b'{}')}.{b64u(os.urandom(64))}"):
            assert (await refused(visit(home, other, wrong), "pass_refused")).extra["why"] == "untrusted"
        await refused(visit(home, other, text, pub="é" * 87), "bad_args")
        await refused(visit(home, other, text, name="thief"), "pass_refused")        # signed for another key
        await refused(home.op("login_pass", sid=web.sid, host="pc-nobody.docketrun.in"), "not_shown")
        monkeypatch.setattr(other.core.clock, "synced", lambda: False)
        assert (await refused(visit(home, other, text), "pass_refused")).extra["why"] == "clock"
        monkeypatch.undo()
        other.pass_time(3700)
        assert (await refused(visit(home, other, text), "pass_refused")).extra["why"] == "old"
        home.pass_time(3700 + 120)
        later = await passed(home, other, await signed_in(home, "second", "192.0.2.20"))
        refusal = await refused(visit(home, other, later, name="second"), "pass_refused")
        assert refusal.extra["why"] == "differ"
        await phone.auth()
        await phone.unlock()
        await phone.act("vpc.login.trust", {"host": home.host, "key": home.core.passes.key, "on": False},
                        seal=phone.seal(pin=PIN))
        assert (await refused(visit(home, other, text), "pass_refused")).extra["why"] == "untrusted"


@scenario
async def test_a_pass_never_brings_back_a_device_that_he_removed_there(lab):
    async with lab() as home, lab(shared=True) as other:
        _, phone = await two_pcs(home, other)
        web = await signed_in(home)
        there = await visit(home, other, await passed(home, other, web))
        await phone.act("vpc.devices.remove", {"device": there.device})
        assert there.device not in other.core.devices.all
        await refused(visit(home, other, await passed(home, other, web)), "revoked")


@scenario
async def test_an_entry_made_by_a_pass_ends_with_the_last_pass(lab):
    async with lab() as home, lab(shared=True) as other:
        await two_pcs(home, other)
        web = await signed_in(home)
        there = await visit(home, other, await passed(home, other, web))
        other.pass_time(3700)
        other.core.sessions.sweep()
        assert {"event": "locked", "sid": there.sid, "reason": "login"} in other.events
        assert (await refused(there.auth(), "pass_refused")).extra["why"] == "old"


@pytest.mark.parametrize("end", ["trust off", "the hour is over", "a newer round", ""])
@scenario
async def test_a_browser_that_came_by_a_pass_unlocks_no_longer_than_the_pass_counts(lab, end):
    """Its open connection too, though he let it control: a new one is refused at that moment."""
    async with lab() as home, lab(shared=True) as other:
        _, phone = await two_pcs(home, other)
        web = await signed_in(home)
        there = await visit(home, other, await passed(home, other, web))
        other.core.devices.change(there.device, control=True)       # as after the number typed on his phone
        if end == "trust off":
            await phone.act("vpc.login.trust", {"host": home.host, "key": home.core.passes.key, "on": False},
                            seal=phone.seal(pin=PIN))
        elif end == "the hour is over":
            other.pass_time(3700)
            other.core.sessions.sweep()
        elif end:
            trusts = other.core.login.data["trusts"]
            other.core.login.write(trusts={**trusts, "round": trusts["round"] + 1})
        if end:
            assert (await refused(there.unlock(), "pass_refused")).extra["why"] == "old"
        else:
            assert (await there.unlock())["unlocked_until"]
        assert (other.core.sessions.until(there.device) is None) == bool(end)
        opened = [line for line in other.audit("unlock") if line["device"] == there.device]
        assert len(opened) == (0 if end else 1)
        await phone.auth()
        await phone.unlock()                                        # nobody else is asked for a pass


@pytest.mark.parametrize("end", ["trust off", "the hour is over"])
@scenario
async def test_a_pass_that_ends_while_the_pin_is_checked_unlocks_nothing(lab, monkeypatch, end):
    async with lab() as home, lab(shared=True) as other:
        await two_pcs(home, other)
        web = await signed_in(home)
        there = await visit(home, other, await passed(home, other, web))
        other.core.devices.change(there.device, control=True)
        check = other.core.pins.check

        async def meanwhile(device, pin):
            await check(device, pin)
            if end == "trust off":
                other.core.passes.trust(home.host, home.core.passes.key, False)
            else:
                other.pass_time(3700)
        monkeypatch.setattr(other.core.pins, "check", meanwhile)
        assert (await refused(there.unlock(), "pass_refused")).extra["why"] == "old"
        assert other.core.sessions.until(there.device) is None
        assert not [line for line in other.audit("unlock") if line["device"] == there.device]


@pytest.mark.parametrize("end", ["trust off", "the hour is over"])
@scenario
async def test_a_pass_that_ends_while_no_page_is_open_is_told_to_the_agent_once(lab, end):
    """Contracts 8: no `locked` can reach it, and the agent may still hold upload addresses of that browser."""
    async with lab() as home, lab(shared=True) as other:
        await two_pcs(home, other)
        web = await signed_in(home)
        there = await visit(home, other, await passed(home, other, web))
        other.core.devices.change(there.device, control=True)
        assert (await there.unlock())["unlocked_until"]
        await other.op("end", sid=there.sid)
        shut = {"event": "revoked", "device": there.device}
        other.events.clear()
        if end == "trust off":
            other.core.passes.trust(home.host, home.core.passes.key, False)
            other.core.sessions.sweep()
            assert shut not in other.events                 # still unlocked: nothing is cut for the look yet
            other.pass_time(other.core.config.switches["idle_minutes"] * 60 + 5)
        else:
            other.pass_time(3700)
        other.core.sessions.sweep()
        other.core.sessions.sweep()
        assert other.events.count(shut) == 1


@scenario
async def test_not_me_at_the_login_pc_reaches_the_other_with_the_next_pass(lab):
    async with lab() as home, lab(shared=True) as other:
        await two_pcs(home, other)
        web = await signed_in(home)
        old = await passed(home, other, web)
        await home.admin("not_me", root=False)
        await home.admin("login_set", user=USER, password=PASSWORD)
        again = await signed_in(home, "again", "192.0.2.20")
        await visit(home, other, await passed(home, other, again), name="again")
        assert (await refused(visit(home, other, old), "pass_refused")).extra["why"] == "old"


@scenario
async def test_not_me_at_a_pc_that_takes_passes_shuts_them_there(lab):
    """The button under `login_changed` of such a PC carries round 0. It may not say "Done already." and do nothing."""
    async with lab() as home, lab(shared=True) as other:
        _, phone = await two_pcs(home, other)
        web = await signed_in(home)
        there = await visit(home, other, await passed(home, other, web))
        assert await other.admin("not_me", root=False, round=0) == {"done": "now", "trust_ended": True}
        await other.settle(lambda: list(other.core.devices.all) == [phone.device])
        assert there.device not in other.core.devices.all
        later = await passed(home, other, web)
        assert (await refused(visit(home, other, later), "pass_refused")).extra["why"] == "untrusted"
        assert await other.admin("not_me", root=False, round=0) == {"done": "already"}


@scenario
async def test_a_pc_that_others_use_gives_no_pass_and_shows_none(lab):
    async with lab(shared=True) as it:
        phone = await with_login(it)
        await refused(phone.act("vpc.login.show", {"host": "pc-x.docketrun.in", "root_pub": b64u(it.core.key.public)}),
                      "refused")
        web = browser_of(it, "web", page="girni")
        await sign_in(it, web)
        await web.auth()
        await refused(it.op("login_pass", sid=web.sid, host="pc-x.docketrun.in"), "not_shown")
