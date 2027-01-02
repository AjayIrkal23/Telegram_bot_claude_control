"""power.reboot, power.off, power.cancel: a countdown that every session sees and can still cancel."""

import json

import pytest

from vpc.common.protocol import VpcError
from vpc.root import guard
from vpc.tests.fixtures.rootlab import PIN, browser, lab, refused, scenario, telegram  # noqa: F401
from vpc.tests.fixtures.rootparts import states

INHIBITORS = ["busctl", "--json=short", "call", "org.freedesktop.login1", "/org/freedesktop/login1"]
QUIET = [
    ["handle-power-key", "mercy", "GNOME handling keypresses", "block", 1000, 4464],
    ["shutdown", "Unattended Upgrades Shutdown", "Stop ongoing upgrades", "delay", 0, 3650],
    ["shutdown", "Google Chrome", "Saving browser state", "block", 1000, 1937426],
]


def held(*rows) -> dict:
    """The answer of ListInhibitors, as mercy gives it."""
    return {"argv": INHIBITORS, "out": json.dumps({"type": "a(ssssuu)", "data": [[*QUIET, *rows]]})}


def planned(it, kind="reboot", seconds=900) -> dict:
    when = int((it.core.clock.wall() + seconds) * 1e6)
    return {"argv": guard.SCHEDULED, "out": json.dumps({"type": "(st)", "data": [kind, when]})}


def runs(it) -> list[list[str]]:
    return [argv for argv in it.argvs() if argv[0] != "busctl"]


@pytest.mark.parametrize("act, verb", [("power.reboot", "reboot"), ("power.off", "poweroff")])
@scenario
async def test_at_once_means_after_ten_seconds(lab, act, verb):
    async with lab(answers=[held()]) as it:
        change = (await it.verb(act, {"delay_min": 0}))["change"]
        assert change["kind"] == "count" and change["seconds"] == 10 and change["undo_act"] == "power.cancel"
        assert "keep_act" not in change and runs(it) == []
        it.pass_time(11)
        await it.settle(lambda: runs(it) == [["systemctl", verb, "--check-inhibitors=no"]])


@scenario
async def test_cancelled_in_the_ten_seconds_nothing_happens(lab):
    async with lab(answers=[held()]) as it:
        await it.verb("power.reboot", {"delay_min": 0})
        await it.verb("power.cancel")
        assert states(it)[-1] == "cancelled"
        it.pass_time(11)
        await it.settle(lambda: not it.core.changes.all())
        assert runs(it) == []


@pytest.mark.parametrize("act, flag", [("power.reboot", "-r"), ("power.off", "-h")])
@pytest.mark.parametrize("minutes", [1, 5, 15, 60])
@scenario
async def test_later_the_system_does_it(lab, act, flag, minutes):
    async with lab(answers=[held()]) as it:
        change = (await it.verb(act, {"delay_min": minutes}))["change"]
        assert change["seconds"] == minutes * 60 and runs(it) == [["shutdown", flag, f"+{minutes}"]]
        await it.verb("power.cancel")
        assert runs(it)[1:] == [["shutdown", "-c"]] and states(it)[-1] == "cancelled"


@scenario
async def test_planned_for_later_it_is_shown_to_whoever_comes_also_after_a_new_start_of_vpc_root(lab):
    async with lab(answers=[held()]) as it:
        phone = await it.ready()
        await phone.act("power.reboot", {"delay_min": 15}, seal=phone.seal(pin=PIN))
        assert it.core.changes.all()[0]["seconds_left"] == 900
        it.pass_time(60)
        it.answer([held(), planned(it, seconds=840)])
        await it.again()
        assert it.core.changes.all() == []
        await phone.auth()
        await it.settle(lambda: states(it) == ["pending"])
        shown = it.core.changes.all()[0]
        assert shown["what"] == "Restart" and 835 < shown["seconds_left"] <= 840
        await phone.unlock()
        await phone.act("power.cancel")
        assert runs(it)[-1] == ["shutdown", "-c"] and states(it)[-1] == "cancelled"
        it.answer([held()])
        await phone.auth()
        assert it.core.changes.all() == []


@scenario
async def test_one_that_somebody_planned_at_the_pc_is_not_overwritten(lab):
    async with lab() as it:
        it.answer([held(), planned(it, "poweroff", 1800)])
        await refused(it.verb("power.reboot", {"delay_min": 5}), "busy")
        assert runs(it) == []


@scenario
async def test_nothing_to_cancel(lab):
    async with lab() as it:
        await refused(it.verb("power.cancel"), "not_found")


@scenario
async def test_not_while_apt_or_fwupd_is_at_work(lab):
    """A PC that is switched off in the middle of dpkg or of a firmware update may not start again."""
    busy = held(["shutdown:sleep:idle", "APT", "APT is installing or removing packages", "block", 0, 99])
    async with lab(answers=[busy]) as it:
        for delay in (0, 15):
            error = await refused(it.verb("power.off", {"delay_min": delay}), "busy")
            assert "APT" in error.msg
        assert runs(it) == [] and it.core.changes.all() == []


@scenario
async def test_who_only_keeps_the_pc_awake_does_not_stop_him(lab):
    """A backup of the system that holds off the sleep, not the shutdown."""
    async with lab(answers=[held(["sleep:idle", "backup", "at work", "block", 0, 99])]) as it:
        await it.verb("power.off", {"delay_min": 15})
        assert runs(it) == [["shutdown", "-h", "+15"]]


@scenario
async def test_apt_that_began_during_the_countdown(lab):
    async with lab(answers=[held()]) as it:
        await it.verb("power.reboot", {"delay_min": 0})
        it.answer([held(["shutdown", "APT", "at work", "block", 0, 99])])
        it.pass_time(11)
        await it.settle(lambda: states(it)[-1] == "failed")
        assert runs(it) == [] and "APT" in it.events[-1]["msg"]


@scenario
async def test_a_logind_that_hangs_does_not_keep_him_from_restarting(lab):
    """That is when he needs it."""
    async with lab() as it:
        real = it.core.runner.recorded

        def stuck(argv, stdin=False):
            if argv[: len(INHIBITORS)] == INHIBITORS:
                raise VpcError("timeout", "busctl took too long.")
            return real(argv, stdin)

        it.core.runner.recorded = stuck
        await it.verb("power.reboot", {"delay_min": 0})
        it.pass_time(11)
        await it.settle(lambda: runs(it) == [["systemctl", "reboot", "--check-inhibitors=no"]])


@scenario
async def test_a_plan_that_the_system_does_not_take_is_no_plan(lab):
    fails = {"argv": ["shutdown", "-r"], "rc": 1, "err": "Failed to schedule shutdown: Access denied\n"}
    async with lab(answers=[fails, held()]) as it:
        error = await refused(it.verb("power.reboot", {"delay_min": 5}), "failed")
        assert "Access denied" in error.msg and it.core.changes.all() == []
