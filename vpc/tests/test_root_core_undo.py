"""What puts a change back: after a failure, at the start, for a restart, and undo.py as a program of its own."""

import asyncio
import base64
import json
import os
import subprocess
import sys

import pytest

from vpc.common.protocol import VpcError
from vpc.root import guard, runner, undo
from vpc.tests.fixtures.rootdevices import PIN  # noqa: F401
from vpc.tests.fixtures.rootlab import browser, lab, refused, scenario, telegram  # noqa: F401
from vpc.tests.fixtures.rootparts import UNDO, changed, install_change, record, states  # noqa: F401


@scenario
async def test_what_cannot_be_put_back_is_told_and_tried_again_at_the_start(lab, monkeypatch):
    monkeypatch.setattr(undo, "PAUSE", 0)
    async with lab(answers=[{"argv": ["nmcli", "radio"], "rc": 8, "err": "NetworkManager is not running."}]) as it:
        phone = await it.ready()
        install_change(it)
        change = await changed(it, phone)
        await phone.act("change.undo_root", {"id": change["id"]})
        assert states(it)[-1] == "failed" and "not running" in it.events[-1]["msg"]
        await it.settle(
            lambda: it.telegram.texts()[-1:] == ["<b>mercy</b>\nWi-Fi off on mercy could not be put back. Look at it."]
        )
        assert it.audit("change_reverted")[0]["detail"]["code"] == "failed"
        it.answer([])
        before = it.argvs().count(UNDO["run"][0])
        await it.again()
        assert it.argvs().count(UNDO["run"][0]) == before + 1
        assert not list(it.core.config.state_dir.glob("*pending*"))


@scenario
async def test_when_keep_fails_the_way_back_stays_armed(lab):
    async with lab() as it:
        phone = await it.ready()

        async def keep():
            raise VpcError("failed", "It could not be saved.")

        install_change(it, keep=keep)
        change = await changed(it, phone)
        await phone.auth()
        await refused(phone.act("change.keep_root", {"id": change["id"]}), "failed")
        it.pass_time(61)
        await it.settle(lambda: states(it)[-1] == "reverted")


@scenario
async def test_off_for_a_while_comes_back_by_itself_and_silently(lab):
    async with lab() as it:
        phone = await it.ready()
        install_change(it, kind="timed", seconds=300)
        change = (await phone.act("net.wifi.radio", {"on": False}))["change"]
        assert "keep_act" not in change and change["kind"] == "timed"
        await it.settle(lambda: states(it) == ["pending"])
        await phone.auth()
        await refused(phone.act("change.keep_root", {"id": change["id"]}), "refused")
        it.pass_time(301)
        await it.settle(lambda: states(it)[-1] == "reverted")
        await asyncio.sleep(0.1)
        assert not any("went back" in t for t in it.telegram.texts())


@scenario
async def test_a_restart_counts_down_beside_a_change_and_can_be_cancelled(lab):
    async with lab() as it:
        phone = await it.ready()
        install_change(it)
        await changed(it, phone)
        gone = []

        async def restart(rctx, args, secret):
            async def apply():
                gone.append(1)

            return {"change": await rctx.guard("count", "Restart", 10, apply=apply)}

        async def cancel(rctx, args, secret):
            if not await rctx.cancel_count():
                raise VpcError("not_found", "Nothing is planned.")

        it.core.areas.verbs.update({"power.reboot": restart, "power.cancel": cancel})
        change = (await phone.act("power.reboot", {"delay_min": 0}, seal=phone.seal(pin=PIN)))["change"]
        assert change["undo_act"] == "power.cancel" and "keep_act" not in change and change["net"] is False
        await refused(phone.act("power.reboot", {"delay_min": 0}, seal=phone.seal(pin=PIN)), "busy")
        await phone.act("power.cancel")
        assert states(it)[-1] == "cancelled"
        it.pass_time(11)
        await asyncio.sleep(1.2)
        assert gone == []
        await refused(phone.act("power.cancel"), "not_found")
        await phone.act("power.reboot", {"delay_min": 0}, seal=phone.seal(pin=PIN))
        it.pass_time(11)
        await it.settle(lambda: gone == [1])


@scenario
async def test_a_restart_that_somebody_planned_at_the_pc_is_shown_and_can_be_cancelled(lab):
    async with lab() as it:
        phone = await it.ready()
        when = int((it.core.clock.wall() + 900) * 1e6)
        it.answer([{"argv": guard.SCHEDULED, "out": json.dumps({"type": "(st)", "data": ["reboot", when]})}])
        await phone.auth()
        await it.settle(lambda: states(it) == ["pending"])
        shown = it.events[-1]
        assert shown["kind"] == "count" and shown["what"] == "Restart" and 895 < shown["seconds_left"] <= 900
        assert await it.core.context().cancel_count() is True
        assert ["shutdown", "-c"] in it.argvs()
        for nothing in ('{"type":"(st)","data":["",0]}', "rubbish", '{"data":["reboot","x"]}', '{"data":["reboot",5]}'):
            it.answer([{"argv": guard.SCHEDULED, "out": nothing}])
            await phone.auth()
        await asyncio.sleep(0.1)
        assert states(it)[-1] == "cancelled"


class Real:
    """A runner that writes down, and puts files back for real."""

    record = False

    def __init__(self):
        self.seen = []

    def __call__(self, argv, timeout=0):
        self.seen.append(argv)
        return 0, "", ""

    restore = runner.Runner.restore


def test_undo_puts_a_file_back_whole_with_its_mode(tmp_path):
    hosts, run = tmp_path / "hosts", Real()
    hosts.write_text("changed")
    path = undo.pending(tmp_path, "abc123")
    path.write_text(
        json.dumps(
            {
                "id": "abc123",
                "kind": "rev",
                "what": "hosts",
                "state": "armed",
                "boot": "another boot",
                "checkpoint": "/nm/1",
                "msg": "",
                "undo": {
                    "run": [["true"]],
                    "files": {str(hosts): {"b64": base64.b64encode(b"before\n").decode(), "mode": 0o644}},
                },
            }
        )
    )
    path.chmod(0o600)
    assert undo.perform(path, run)["state"] == "undone"
    assert hosts.read_bytes() == b"before\n" and hosts.stat().st_mode & 0o777 == 0o644
    assert run.seen == [["true"]]  # the point of another boot does not exist any more
    hosts.write_text("later")
    undo.perform(path, run)
    assert hosts.read_text() == "later" and run.seen == [["true"]]  # once


def test_undo_runs_as_a_program_of_its_own(tmp_path):
    state = tmp_path / "state"
    state.mkdir()
    (tmp_path / "root.json").write_text(
        json.dumps(
            {
                "pc": "mercy",
                "host": "h",
                "shared": False,
                "user": "x",
                "uid": os.getuid(),
                "owner_ids": [1],
                "bot_ids": [1],
                "origins": ["https://h"],
                "state_dir": str(state),
                "exec": "record",
            }
        )
    )
    path = undo.pending(state, "abc123")
    path.write_text(
        json.dumps(
            {
                "id": "abc123",
                "kind": "rev",
                "what": "x",
                "state": "armed",
                "boot": undo.boot(),
                "checkpoint": "/nm/1",
                "msg": "",
                "undo": UNDO,
            }
        )
    )
    path.chmod(0o600)
    done = subprocess.run(
        [sys.executable, "-I", undo.__file__, "abc123"],
        timeout=20,
        env={"VPC_TEST": "1", "VPC_ROOT_CONFIG": str(tmp_path / "root.json")},
    )
    assert done.returncode == 0 and json.loads(path.read_text())["state"] == "undone"
    assert [json.loads(line)["argv"][-1] for line in (state / "exec.log").read_text().splitlines()] == ["/nm/1", "on"]


@pytest.mark.parametrize("name", ["../../etc/x", "", "a/b", "A", "x" * 25])
def test_undo_takes_only_an_id(tmp_path, name):
    with pytest.raises(ValueError):
        undo.pending(tmp_path, name)
