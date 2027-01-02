"""How a session, an unlock and a visit end: what was open through them is cut, and the log says why."""

import asyncio

import pytest

from vpc.root import store
from vpc.tests.fixtures.rootdevices import PIN  # noqa: F401
from vpc.tests.fixtures.rootlab import browser, lab, refused, scenario, telegram  # noqa: F401
from vpc.tests.fixtures.rootparts import Asking, approve, phone_seal, record  # noqa: F401
from vpc.tests.test_root_core_edges import full


class Line:
    """The connection of a root terminal."""

    cut = False

    def abort(self) -> None:
        self.cut = True


@pytest.mark.parametrize("how", ["his window", "removed", "his lock", "no use", "everything", "off"])
@scenario
async def test_a_root_terminal_does_not_outlive_the_right_to_it(lab, how):
    async with lab() as it:
        phone, line = await it.ready(), Line()
        task = asyncio.create_task(asyncio.sleep(60))
        it.core.tickets.hold(phone.sid, task, line)
        if how == "his window":
            await it.op("end", sid=phone.sid)
        elif how == "removed":
            await it.admin("remove", root=False, device=phone.device)
        elif how == "his lock":
            await phone.act("auth.lock")
        elif how == "no use":
            it.pass_time(901)
            it.core.sessions.sweep()
        else:
            await it.admin("lock_all" if how == "everything" else "off", root=False)
        await asyncio.wait([task], timeout=2)
        assert line.cut and task.cancelled()


@pytest.mark.parametrize("by, seconds, reason", [("pin", 901, "idle"), ("bio", 4 * 3600 + 1, "expired")])
@scenario
async def test_an_unlock_that_ran_out_is_told_to_the_page_and_noted(lab, by, seconds, reason):
    async with lab() as it:
        phone = await it.ready()
        it.core.sessions.unlock(phone.device, by)
        it.events.clear()
        it.pass_time(seconds - 2)
        it.core.sessions.sweep()
        assert it.events == []
        it.pass_time(2)
        it.core.sessions.sweep()
        assert it.events == [{"event": "locked", "sid": phone.sid, "reason": reason}]
        assert [(line["detail"], line["device"]) for line in it.audit("lock")] == [({"reason": reason}, phone.device)]


@scenario
async def test_only_for_today_goes_on_while_one_window_is_left(lab):
    async with lab() as it:
        phone = await it.ready()
        guest = await Asking(it, own=False).ask()
        await approve(phone, guest.number)
        await guest.phone.auth(nonce=guest.nonce)
        first = guest.phone.sid
        await guest.phone.auth()
        await it.op("end", sid=first)
        it.pass_time(400)
        it.core.devices.sweep()
        assert (await it.op("check", sid=guest.phone.sid))["unlocked"]
        await it.op("end", sid=guest.phone.sid)
        assert list(it.core.devices.all) == [phone.device]


@scenario
async def test_lock_everything_ends_the_fingers_also_when_the_disk_does_not_take_it(lab, monkeypatch):
    async with lab() as it:
        phone = await it.ready()
        sealed = phone_seal(phone, pin=PIN)
        token = phone.reply((await it.op("bio_enroll", sid=phone.sid, seal=sealed))["reply"])["bio"]
        with monkeypatch.context() as broken:
            broken.setattr(store, "write", full)
            await refused(it.admin("lock_all", root=False), "failed")
        assert (await it.op("check", sid=phone.sid))["unlocked"] is False
        await refused(phone.unlock(bio=token), "wrong_token")
        await phone.unlock()


@scenario
async def test_signing_out_on_a_disk_that_refuses_is_said_and_out_all_the_same(lab, monkeypatch):
    """The entry would be back with the next start, and he had heard "Signed out."."""
    async with lab() as it:
        phone = await it.ready()
        pc, later = [await it.ready(name, tg=False, platform="browser") for name in ("pc", "later")]
        with monkeypatch.context() as broken:
            broken.setattr(store, "write", full)
            await refused(pc.act("auth.signout"), "failed")
            await it.settle(lambda: pc.device not in it.core.devices.all)
        await refused(pc.auth(), "revoked")
        assert await later.act("auth.signout") == {"result": None}
        await it.settle(lambda: list(it.core.devices.all) == [phone.device])


@scenario
async def test_the_last_use_is_on_the_disk_when_the_window_closes(lab):
    async with lab() as it:
        phone = await it.ready()
        it.pass_time(600)
        await it.op("end", sid=phone.sid)
        entry = store.read(it.core.store.path("devices"))["devices"][phone.device]
        assert abs(entry["last_used"] - it.core.clock.now()) < 30


@pytest.mark.parametrize("act, args", [("vpc.pair.code", {}), ("net.wifi.share", {"uuid": "u" * 36})])
@scenario
async def test_a_secret_answer_wants_a_seal_to_go_back_in(lab, act, args):
    """The agent carries the answer, and must not be able to read it."""
    async with lab(switches={"danger_minutes": 240}) as it:
        phone, seen = await it.ready(), record(it, act)
        error = await refused(phone.act(act, args), "bad_args")
        assert "needs a seal" in error.msg and seen == []


@scenario
async def test_a_connection_that_he_changed_himself_is_not_put_back_later(lab, monkeypatch):
    """Without Keep: a way back that is kept from before would undo what he did now."""
    async with lab() as it:
        phone, told, uuid = await it.ready(), [], "11111111-2222-4333-8444-555555555555"

        async def outdate(newer):
            told.append(newer)

        monkeypatch.setattr(it.core.changes.way, "outdate", outdate)
        record(it, "net.autoconnect")
        await phone.act("net.autoconnect", {"uuid": uuid, "on": False, "priority": 0})
        assert told == [{uuid}]
        record(it, "net.wifi.share")
        await phone.act("net.wifi.share", {"uuid": uuid}, seal=phone.seal(pin=PIN))
        record(it, "net.autoconnect", {"change": {"id": "c"}})
        await phone.act("net.autoconnect", {"uuid": uuid, "on": True, "priority": 0})
        assert told == [{uuid}]  # looking changes nothing, and one with Keep sees to it itself
