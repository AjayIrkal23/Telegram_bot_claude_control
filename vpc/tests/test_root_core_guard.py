"""Changes with a way back: armed before they are made, kept only over a new connection, undone once in every case."""

import asyncio
import json

import pytest

from vpc.common.protocol import VpcError
from vpc.root import undo
from vpc.tests.fixtures.rootlab import browser, lab, refused, scenario, telegram  # noqa: F401
from vpc.tests.fixtures.rootparts import DEVICE, POINT, UNDO, changed, commands, install_change, states  # noqa: F401


@scenario
async def test_a_change_answers_first_arms_then_applies_and_is_kept_over_a_new_connection(lab):
    async with lab(answers=[DEVICE, POINT]) as it:
        phone, kept = await it.ready(), []

        async def keep():
            kept.append(undo.pending(it.core.config.state_dir, answer["id"]).exists())

        install_change(it, keep=keep)
        answer = (await phone.act("net.wifi.radio", {"on": False}))["change"]
        assert answer == {
            "id": answer["id"],
            "kind": "rev",
            "what": "Wi-Fi off",
            "net": True,
            "seconds": 60,
            "seconds_left": 60,
            "state": "applying",
            "keep_act": "change.keep_root",
            "undo_act": "change.undo_root",
        }
        assert it.made == [] and commands(it) == []  # nothing before the answer
        await it.settle(lambda: states(it) == ["pending"])
        assert commands(it) == [
            DEVICE["argv"] + ["s", "wlan0"],
            POINT["argv"] + ["aouu", "1", "/nm/Devices/3", "90", "0"],
            [
                "systemd-run",
                f"--unit=vpc-undo-{answer['id']}",
                "--on-active=60",
                "--timer-property=AccuracySec=1s",
                "/usr/bin/python3",
                "-I",
                "/opt/vpc/vpc/root/undo.py",
                answer["id"],
            ],
            ["nmcli", "radio", "wifi", "off"],
        ]
        note = json.loads(undo.pending(it.core.config.state_dir, answer["id"]).read_text())
        assert note["state"] == "armed" and note["undo"] == UNDO and note["checkpoint"] == "/nm/Checkpoint/1"
        await refused(phone.act("change.keep_root", {"id": answer["id"]}), "refused")  # the old connection
        await phone.auth()
        await phone.act("change.keep_root", {"id": answer["id"]})
        assert kept == [True] and states(it)[-1] == "kept"
        assert commands(it)[-2:] == [
            ["busctl", "call", *undo.NM, "CheckpointDestroy", "o", "/nm/Checkpoint/1"],
            ["systemctl", "stop", f"vpc-undo-{answer['id']}.timer"],
        ]
        assert not list(it.core.config.state_dir.glob("*pending*"))
        assert it.audit("change_kept")[0]["detail"] == {"what": "Wi-Fi off"}
        it.pass_time(100)
        await asyncio.sleep(1.2)
        assert states(it)[-1] == "kept" and UNDO["run"][0] not in it.argvs()


@scenario
async def test_the_agents_word_for_a_new_socket_is_not_enough(lab):
    """opened_at comes from the agent; vpc-root also knows when it saw the session begin."""
    async with lab() as it:
        phone = await it.ready()
        install_change(it)
        change = await changed(it, phone)
        sent = phone.signed("change.keep_root", {"id": change["id"]})
        await refused(it.op("act", **{**sent, "opened_at": it.core.clock.wall() + 1000}), "refused")
        await phone.auth()
        sent = phone.signed("change.keep_root", {"id": change["id"]})
        await refused(it.op("act", **{**sent, "opened_at": it.core.clock.wall() - 1000}), "refused")


@scenario
async def test_without_keep_it_goes_back_after_sixty_seconds(lab):
    async with lab(answers=[DEVICE, POINT]) as it:
        phone = await it.ready()
        install_change(it)
        change = await changed(it, phone)
        it.pass_time(55)
        await asyncio.sleep(1.2)
        assert states(it) == ["pending"]
        it.pass_time(5)
        await it.settle(lambda: states(it)[-1] == "reverted")
        assert commands(it)[-3:] == [
            ["busctl", "call", *undo.NM, "CheckpointRollback", "o", "/nm/Checkpoint/1"],
            UNDO["run"][0],
            ["systemctl", "stop", f"vpc-undo-{change['id']}.timer"],
        ]
        assert it.argvs().count(UNDO["run"][0]) == 1
        await it.settle(lambda: any("went back" in t for t in it.telegram.texts()))
        assert it.telegram.texts()[-1] == "<b>mercy</b>\nWi-Fi off on mercy went back after 60\u00a0s."
        await phone.auth()
        await refused(phone.act("change.keep_root", {"id": change["id"]}), "not_found")


@scenario
async def test_he_can_take_it_back_himself_without_a_message(lab):
    async with lab() as it:
        phone = await it.ready()
        install_change(it)
        change = await changed(it, phone)
        await phone.act("change.undo_root", {"id": change["id"]})
        assert states(it)[-1] == "reverted" and UNDO["run"][0] in it.argvs()
        await asyncio.sleep(0.1)
        assert not any("went back" in t for t in it.telegram.texts())


@scenario
async def test_what_cannot_be_applied_is_taken_back_at_once(lab):
    async with lab() as it:
        phone = await it.ready()
        install_change(it, fail="Wrong password.")
        await phone.act("net.wifi.radio", {"on": False})
        await it.settle(lambda: states(it) == ["failed"])
        assert it.events[-1]["msg"] == "Wrong password." and UNDO["run"][0] in it.argvs()


@pytest.mark.parametrize(
    "broken",
    [
        {"argv": ["systemd-run"], "rc": 1, "err": "no bus"},
        {"argv": ["busctl"], "rc": 1, "err": "no NetworkManager"},
        "disk",
    ],
)
@scenario
async def test_without_a_way_back_nothing_is_changed(lab, broken, monkeypatch):
    async with lab(answers=[broken] if broken != "disk" else []) as it:
        phone = await it.ready()
        if broken == "disk":

            def full(path, data):
                raise VpcError("failed", "The disk is full.")

            monkeypatch.setattr("vpc.root.wayback.store.write", full)
        install_change(it)
        await phone.act("net.wifi.radio", {"on": False})
        await it.settle(lambda: states(it) == ["failed"])
        assert it.made == [] and not list(it.core.config.state_dir.glob("*pending*"))
        await phone.act("net.wifi.radio", {"on": False})  # and nothing blocks the next one


@scenario
async def test_only_one_at_a_time_also_when_two_come_together(lab):
    async with lab() as it:
        phone = await it.ready()

        async def prepare():
            await asyncio.sleep(0.05)

        install_change(it, prepare=prepare)
        both = await asyncio.gather(
            *(phone.act("net.wifi.radio", {"on": False}) for _ in range(2)), return_exceptions=True
        )
        assert [getattr(b, "code", None) for b in both] == [None, "busy"]


@scenario
async def test_what_prepare_refuses_leaves_nothing_and_what_it_reads_is_the_way_back(lab):
    async with lab() as it:
        phone = await it.ready()

        async def no():
            raise VpcError("refused", "Wi-Fi is the only link.")

        install_change(it, prepare=no)
        await refused(phone.act("net.wifi.radio", {"on": False}), "refused")

        async def read():
            return {"run": [["nmcli", "connection", "up", "uuid", "before"]]}

        install_change(it, prepare=read)
        change = await changed(it, phone)
        await phone.act("change.undo_root", {"id": change["id"]})
        assert ["nmcli", "connection", "up", "uuid", "before"] in it.argvs()


@scenario
async def test_what_was_not_kept_goes_back_when_the_service_starts_again(lab):
    async with lab() as it:
        phone = await it.ready()
        install_change(it)
        await changed(it, phone)
        await it.again()
        assert it.argvs().count(UNDO["run"][0]) == 1
        assert not list(it.core.config.state_dir.glob("*pending*"))
        await it.settle(lambda: any("went back" in t for t in it.telegram.texts()))
        await it.again()
        assert it.argvs().count(UNDO["run"][0]) == 1


@scenario
async def test_the_timer_and_keep_cannot_both_win(lab):
    """undo.py has done its work a moment before Keep arrives."""
    async with lab() as it:
        phone = await it.ready()
        install_change(it)
        change = await changed(it, phone)
        with undo.lock(it.core.config.state_dir):
            undo.perform(undo.pending(it.core.config.state_dir, change["id"]), it.core.runner)
        await phone.auth()
        await refused(phone.act("change.keep_root", {"id": change["id"]}), "refused")
        it.pass_time(61)
        await it.settle(lambda: states(it)[-1] == "reverted")
        assert it.argvs().count(UNDO["run"][0]) == 1
