"""Rules of a change with a way back that no other test held: each of these fails when its rule is taken out."""

import asyncio
import time

import pytest

from vpc.common.protocol import VpcError
from vpc.root import guard, undo
from vpc.tests.fixtures.rootlab import browser, lab, refused, scenario, telegram  # noqa: F401
from vpc.tests.fixtures.rootparts import DEVICE, POINT, UNDO, changed, commands, install_change, states

BACK = UNDO["run"][0]
DESTROY = ["busctl", "call", *undo.NM, "CheckpointDestroy", "o", "/nm/Checkpoint/1"]


def note(it, change: dict):
    return undo.pending(it.core.config.state_dir, change["id"])


async def keep(it, change: dict) -> None:
    """Keep over a new connection, straight from the ops, without a turn of the loop before."""
    clock = it.core.clock
    await it.core.changes.keep_it(change["id"], clock.now() + 1, clock.wall() + 1, "a" * 16)


@scenario
async def test_keep_comes_too_late_when_the_time_is_over(lab):
    async with lab() as it:
        phone = await it.ready()
        install_change(it)
        change = await changed(it, phone)
        it.pass_time(60)  # the tick has not seen it yet
        await refused(keep(it, change), "refused")
        await it.settle(lambda: states(it)[-1] == "reverted")
        assert it.argvs().count(BACK) == 1 and not it.audit("change_kept")


@scenario
async def test_nothing_new_begins_while_earlier_changes_are_still_being_taken_back(lab):
    async with lab() as it:
        phone = await it.ready()
        install_change(it)
        it.core.changes.ready = False
        await refused(phone.act("net.wifi.radio", {"on": False}), "busy")
        it.core.changes.ready = True
        await changed(it, phone)


@scenario
async def test_a_change_that_does_not_end_is_taken_back(lab, monkeypatch):
    """nmcli may wait for a password at the screen for ever; NetworkManager's own point would end meanwhile."""
    monkeypatch.setattr(guard, "APPLY_MAX", 0.2)
    async with lab() as it:

        async def apply():
            await asyncio.sleep(50)

        await it.core.changes.start("rev", "Wi-Fi", 60, apply=apply, undo=UNDO)
        await it.settle(lambda: states(it) == ["failed"])
        assert it.argvs().count(BACK) == 1


@scenario
async def test_a_change_that_is_being_made_or_undone_is_not_undone_beside_it(lab, monkeypatch):
    async with lab() as it:
        going = asyncio.Event()

        async def apply():
            await going.wait()
            it.made = True

        change = await it.core.changes.start("rev", "Wi-Fi", 60, apply=apply, undo=UNDO)
        await it.settle(lambda: note(it, change).exists())
        for work in (it.core.changes.undo_it(change["id"], "a" * 16), keep(it, change)):
            assert "still being made" in (await refused(work, "busy")).msg
        assert BACK not in it.argvs()
        going.set()
        await it.settle(lambda: states(it) == ["pending"])
        both = await asyncio.gather(
            *(it.core.changes.undo_it(change["id"], "a" * 16) for _ in range(2)), return_exceptions=True
        )
        assert [getattr(b, "code", None) for b in both] == [None, "busy"]
        assert it.made and it.argvs().count(BACK) == 1


@scenario
async def test_a_restart_that_has_begun_cannot_be_cancelled(lab):
    """The app would say "cancelled" while the PC goes down."""
    async with lab() as it:
        begun, end = asyncio.Event(), asyncio.Event()

        async def apply():
            begun.set()
            await end.wait()

        await it.core.changes.start("count", "Restart", 10, apply=apply)
        it.pass_time(11)
        await asyncio.wait_for(begun.wait(), 5)
        assert "too late" in (await refused(it.core.changes.cancel(), "refused")).msg
        assert states(it)[-1] == "applying"
        end.set()


@scenario
async def test_when_the_timer_does_not_start_the_point_of_networkmanager_goes_too(lab):
    """Left behind it would take the port back after 90 s, over whatever he has done by then."""
    async with lab(answers=[DEVICE, POINT, {"argv": ["systemd-run"], "rc": 1, "err": "no bus"}]) as it:
        phone = await it.ready()
        install_change(it)
        await phone.act("net.wifi.radio", {"on": False})
        await it.settle(lambda: states(it) == ["failed"])
        assert it.made == [] and commands(it)[-1] == DESTROY


@scenario
async def test_what_networkmanager_does_not_let_stay_is_not_called_kept(lab):
    async with lab(answers=[DEVICE, POINT, {"argv": DESTROY, "rc": 1, "err": "no"}]) as it:
        phone = await it.ready()
        install_change(it)
        change = await changed(it, phone)
        assert "goes back by itself" in (await refused(keep(it, change), "failed")).msg
        assert note(it, change).exists() and states(it)[-1] == "pending" and not it.audit("change_kept")
        it.pass_time(60)
        await it.settle(lambda: states(it)[-1] == "reverted")
        assert BACK in it.argvs()


@scenario
async def test_keep_waits_for_an_undo_that_is_at_work(lab):
    """undo.py runs in a process of its own: only the lock on the disk is between the two."""
    async with lab() as it:
        phone, kept = await it.ready(), []

        async def last():
            kept.append(True)

        install_change(it, keep=last)
        change = await changed(it, phone)
        with undo.lock(it.core.config.state_dir):
            keeping = asyncio.ensure_future(keep(it, change))
            await asyncio.sleep(0.3)
            assert not keeping.done() and not kept
            undo.perform(note(it, change), it.core.runner)
        await refused(keeping, "refused")
        assert not kept


@scenario
async def test_what_can_never_be_put_back_is_tried_at_two_starts_and_then_told_no_more(lab, monkeypatch):
    monkeypatch.setattr(undo, "PAUSE", 0)
    async with lab(answers=[{"argv": BACK, "rc": 1, "err": "no such device"}]) as it:
        phone = await it.ready()
        install_change(it)
        await changed(it, phone)
        for tried in (undo.TRIES, 2 * undo.TRIES, 2 * undo.TRIES):
            await it.again()
            assert it.argvs().count(BACK) == tried
        assert not list(it.core.config.state_dir.glob("*pending*"))


@scenario
async def test_what_the_timer_could_not_undo_waits_for_the_next_start(lab, monkeypatch):
    monkeypatch.setattr(undo, "PAUSE", 0)
    async with lab(answers=[{"argv": BACK, "rc": 1, "err": "no such device"}]) as it:
        phone = await it.ready()
        install_change(it)
        change = await changed(it, phone)
        with undo.lock(it.core.config.state_dir):
            undo.perform(note(it, change), it.core.runner)
        it.pass_time(60)
        await it.settle(lambda: states(it)[-1] == "failed")
        assert it.argvs().count(BACK) == undo.TRIES and note(it, change).exists()
        assert "no such device" in it.events[-1]["msg"]


@pytest.mark.parametrize("fails, state", [(2, "undone"), (3, "failed")])
def test_a_step_that_fails_is_tried_three_times(tmp_path, monkeypatch, fails, state):
    """At a start NetworkManager answers only after a moment."""
    from vpc.root import store

    monkeypatch.setattr(time, "sleep", lambda _: None)
    tries = []

    def run(argv, timeout):
        tries.append(argv)
        if len(tries) <= fails:
            raise VpcError("timeout", "nmcli took too long.")
        return 0, "", ""

    path = tmp_path / "pending-a.json"
    store.write(path, b'{"what": "x", "state": "armed", "boot": "", "checkpoint": "", "undo": {"run": [["a"]]}}')
    assert undo.perform(path, run)["state"] == state and len(tries) == 3
