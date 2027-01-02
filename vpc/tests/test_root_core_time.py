"""The time of day jumps by three months: the PC starts with an empty clock battery, or a time server or somebody sets
it. Nothing stays unlocked for it, nothing old is undone, and he gets in once the time is right."""

import asyncio
import json
import types

import pytest

from vpc.root import guard
from vpc.root.clock import Clock
from vpc.tests.fixtures.rootdevices import PIN
from vpc.tests.fixtures.rootlab import browser, lab, refused, scenario, telegram  # noqa: F401
from vpc.tests.fixtures.rootparts import changed, commands, install_change, states

MONTHS = 92 * 86400
BOTH = pytest.mark.parametrize("jump", [MONTHS, -MONTHS], ids=["forward", "back"])


@pytest.fixture
def day(monkeypatch):
    """off: so far is the PC's time of day wrong; synced: whether a time server steers it. pass_time moves both clocks,
    as time does; off moves only the time of day."""
    now = types.SimpleNamespace(off=0.0, synced=True)
    wall, init = Clock.wall, Clock.__init__

    def made(self, *args, **more):
        init(self, *args, **more)
        self._synced = lambda: now.synced

    monkeypatch.setattr(Clock, "wall", lambda self: wall(self) + now.off)
    monkeypatch.setattr(Clock, "__init__", made)
    return now


def true(it, ago: float = 0) -> dict:
    """A proof dated `ago` before the PC's time of day, with its error."""
    return {"init_data": it.telegram.init_data(Clock(it.settings["clock"]).wall() - ago)}


async def boots(it, day, off: float) -> None:
    """The PC was off for an hour, comes up with this time, and no time server has answered yet."""
    day.synced, day.off = False, 0.0
    folder = it.core.config.state_dir.parent
    await it.__aexit__(None, None, None)
    (folder / "clock").write_text(str(float((folder / "clock").read_text()) + 3600))
    day.off = off
    await it.__aenter__()
    await asyncio.sleep(1.1)  # what ends by itself is looked at once a second


async def is_right(it, day) -> None:
    day.off, day.synced = 0.0, True
    await asyncio.sleep(1.1)


@pytest.mark.parametrize("synced", [True, False])
@BOTH
@scenario
async def test_a_jump_while_it_runs_changes_no_wait(lab, day, jump, synced):
    async with lab() as it:
        phone, pc = await it.ready(), await it.ready("pc", tg=False, platform="browser")
        code = (await it.admin("pair"))["code"]
        install_change(it)
        await changed(it, phone)
        old, sealed = phone.signed("vpc.audit", {"limit": 1}), pc.sealed
        day.off, day.synced = jump, synced
        await asyncio.sleep(1.2)
        assert states(it)[-1] == "pending"  # not undone before its 60 s
        assert (await it.op("check", sid=pc.sid))["unlocked"] is True
        await it.op("act", **old)
        await refused(it.op("act", **old), "refused")  # nothing is good for a second time
        await refused(it.op("unlock", sid=pc.sid, seal=sealed), "bad_args")
        it.pass_time(61)
        await it.settle(lambda: states(it)[-1] == "reverted")
        it.pass_time(240)
        await refused(it.phone("two", tg=False).pair(code=code), "refused")  # five minutes are over
        it.pass_time(601)
        for device in (phone, pc):
            assert (await it.op("check", sid=device.sid))["unlocked"] is False
        await pc.auth()
        await pc.unlock()
        assert it.core.audit.verify()["ok"] is True


@BOTH
@scenario
async def test_a_start_with_a_wrong_time_opens_and_loses_nothing(lab, day, jump):
    async with lab() as it:
        phone, pc = await it.ready(), await it.ready("pc", tg=False, platform="browser")
        guest = await it.ready("guest", tg=False, platform="browser")
        for _ in range(5):
            await refused(guest.unlock(pin="999111"), "wrong_pin" if _ < 4 else "locked_out")
        install_change(it)
        change = await changed(it, phone)
        await phone.auth()
        await phone.act("change.keep_root", {"id": change["id"]})
        before = len(commands(it))
        await boots(it, day, jump)
        assert commands(it)[before:] == []  # what he has kept stays
        for device in (phone, pc, guest):
            await refused(it.op("check", sid=device.sid), "locked")
        assert {phone.device, pc.device, guest.device} == set(it.core.devices.all)
        assert (await pc.auth())["unlocked_until"] is None
        await refused(phone.auth(**true(it, ago=13 * 3600)), "bad_init_data")
        await is_right(it, day)
        assert {phone.device, pc.device, guest.device} == set(it.core.devices.all)
        for synced in (True, False):  # the time server may be out of reach again
            day.synced = synced
            await refused(phone.auth(**true(it, ago=13 * 3600)), "bad_init_data")
            for device, more in ((phone, true(it)), (pc, {})):
                await device.auth(**more)
                await device.unlock()
        assert it.core.audit.verify()["ok"] is True
        rows = (await phone.act("vpc.audit", {"limit": 200}))["result"]["rows"]
        assert [row["seq"] for row in rows] == list(range(rows[0]["seq"], 0, -1))
        await boots(it, day, 0)
        await phone.auth(**true(it))


@BOTH
@scenario
async def test_a_pause_after_wrong_pins_is_no_shorter_and_not_for_ever(lab, day, jump):
    async with lab() as it:
        pc = await it.ready("pc", tg=False, platform="browser")
        for number in range(5):
            await refused(pc.unlock(pin="999111"), "wrong_pin" if number < 4 else "locked_out")
        day.off, day.synced = jump, False
        await refused(pc.unlock(), "locked_out")
        it.pass_time(800)
        await it.again()
        await pc.auth()
        await refused(pc.unlock(), "locked_out")
        it.pass_time(101)
        await pc.unlock()


@scenario
async def test_a_long_time_off_counts_once_a_time_server_says_so(lab, day):
    """Forty days at once: as good as a wrong clock, until somebody knows better."""
    async with lab() as it:
        phone, pc = await it.ready(), await it.ready("pc", tg=False, platform="browser")
        it.pass_time(60 * 86400)
        await boots(it, day, 40 * 86400)
        assert pc.device in it.core.devices.all
        day.synced = True  # it was right
        await it.settle(lambda: pc.device not in it.core.devices.all)
        assert phone.device in it.core.devices.all


def test_what_root_once_trusted_does_not_make_old_dates_fresh_later(day, tmp_path):
    """`vpc pair` at a PC with a wrong clock says that it is right. The time server knows better, and from then on the
    clock set back opens nothing again."""
    clock = Clock(synced=None)
    clock.start(clock.wall())
    day.off, day.synced = -MONTHS, False
    clock.trust()
    assert abs(clock.signed() - clock.wall()) < 1
    day.off, day.synced = 0, True
    clock.look()
    day.off, day.synced = -30 * 86400, False
    assert clock.signed() - clock.wall() > 29 * 86400


@scenario
async def test_and_not_after_the_next_start_either(lab, day):
    async with lab() as it:
        phone = await it.ready()
        day.off, day.synced = -MONTHS, False
        await it.admin("pair")
        await is_right(it, day)
        await boots(it, day, -30 * 86400)
        await refused(phone.auth(**true(it)), "bad_init_data")  # the PC is 30 days behind: a proof of 30 days ago


@scenario
async def test_what_root_at_the_pc_said_holds_after_the_next_start(lab, day):
    """The clock was wrong ahead and is put back by hand; `vpc pair` says that the time of day is right."""
    async with lab() as it:
        phone = await it.ready()
        day.off, day.synced = -MONTHS, False
        await it.admin("pair")
        saved = json.loads((it.core.config.state_dir / "state.json").read_text())
        assert saved["lead"] > MONTHS - 60  # written at once: a power cut right after loses nothing
        await it.again()
        await phone.auth(**true(it))


def test_a_time_server_is_believed_from_the_first_moment(day):
    """Forty days off, and the clock is steered already: no waiting at the time written down."""
    clock = Clock(synced=None)
    clock.start(clock.wall() - 40 * 86400)
    assert abs(clock.now() - clock.wall()) < 1


@scenario
async def test_a_restart_that_we_call_cancelled_does_not_come_months_later(lab, day):
    """logind plans by the time of day: after the clock went back, the minute he had chosen lies three months ahead."""
    async with lab() as it:
        phone = await it.ready()
        day.off = MONTHS
        await phone.act("power.reboot", {"delay_min": 15}, seal=phone.seal(pin=PIN))
        await it.settle(lambda: states(it)[-1] == "pending")
        day.off = 0
        assert ["shutdown", "-c"] not in it.argvs()
        it.pass_time(900 + guard.DOWN_MAX + 1)
        await it.settle(lambda: states(it)[-1] == "cancelled")
        await it.settle(lambda: ["shutdown", "-c"] in it.argvs())
