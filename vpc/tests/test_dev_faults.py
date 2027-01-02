"""What a second reader found by breaking things: a drive that carries the system, a slow stick, a missing program, the
words of BlueZ, a sound server that ends in the middle, print jobs and queues as CUPS really prints them."""
import asyncio

import pytest
from dbus_fast import Message, Variant
from pulsectl._pulsectl import LibPulse
from test_dev_bluetooth import HEADSET, adapter, until  # noqa: F401
from test_dev_bluetooth import run as with_bluez
from test_dev_media_drives import PLAYER, UDISKSCTL, run
from test_dev_printers_camera import RUNS
from test_dev_sound import Server
from test_dev_sound import ctx as sound_ctx
from vpc.agent.areas import devices
from vpc.agent.context import VpcError
from vpc.agent.devices import bluetooth, camera, drives, media, pairing, printers, sound
from vpc.tests.data.net_dev.dbusfake import BlueZ, Player, UDisks, _block
from vpc.tests.data.net_dev.fakes import FakeCtx

BASE = "/org/freedesktop/UDisks2"
FACE = "org.freedesktop.UDisks2"
BUSY = "Error unmounting /dev/sda1: GDBus.Error:org.freedesktop.UDisks2.Error.DeviceBusy: target is busy\n"


# drives

def test_the_opened_encrypted_disk_of_the_pc_itself_stays_the_systems():
    class Root(UDisks):
        def __init__(self, address):
            super().__init__(address)
            nvme = f"{BASE}/block_devices/nvme0n1p2"
            del self.objects[nvme][f"{FACE}.Filesystem"]
            self.objects[nvme][f"{FACE}.Encrypted"] = {"CleartextDevice": Variant("o", f"{BASE}/block_devices/dm_2d1")}
            self.objects[f"{BASE}/block_devices/dm_2d1"] = {
                f"{FACE}.Block": _block("/dev/dm-1", "/", HintSystem=("b", True), CryptoBackingDevice=("o", nvme)),
                f"{FACE}.Filesystem": {"MountPoints": Variant("aay", [b"/\0"])}}

    async def work(udisks, ctx):
        row = next(r for r in (await drives.read(ctx, {}))["rows"] if r["mounted_at"] == "/")
        assert row["system"] and not row["removable"]
        with pytest.raises(VpcError) as refused:
            await drives.unmount(ctx, {"id": "dm_2d1"})
        assert refused.value.code == "refused" and not ctx.ran
    run(Root, work)


def test_a_pc_that_runs_from_a_usb_disk_shows_that_disk_as_the_systems():
    """The page draws buttons for what is removable and not the system's: each of them would only be refused."""
    class Usb(UDisks):
        def __init__(self, address):
            super().__init__(address)
            self.objects[f"{BASE}/block_devices/sda1"][f"{FACE}.Filesystem"]["MountPoints"] = Variant("aay", [b"/\0"])

    async def work(udisks, ctx):
        rows = {r["device"]: r for r in (await drives.read(ctx, {}))["rows"]}
        assert rows["/dev/sda1"]["system"] and rows["/dev/sda2"]["system"]      # the whole stick, not one part of it
        assert rows["/dev/sdb1"]["system"] is True
    run(Usb, work)


def test_a_built_in_disk_and_a_hidden_part_are_left_alone_also_when_udisks_does_not_call_them_the_systems():
    class Quiet(UDisks):
        def __init__(self, address):
            super().__init__(address)
            blocks = f"{BASE}/block_devices"
            self.objects[f"{blocks}/sdb1"][f"{FACE}.Block"]["HintSystem"] = Variant("b", False)
            self.objects[f"{blocks}/sda1"][f"{FACE}.Block"]["HintIgnore"] = Variant("b", True)

    async def work(udisks, ctx):
        for ident in ("sdb1", "sda1"):
            with pytest.raises(VpcError) as refused:
                await drives.unmount(ctx, {"id": ident})
            assert refused.value.code == "refused" and not ctx.ran
    run(Quiet, work)


def test_a_drive_in_use_is_said_so_also_without_lsof():
    class Without(FakeCtx):
        async def run(self, argv, **more):
            if argv[0] == "lsof":
                raise VpcError("not_supported", "lsof is not installed here.")
            return await super().run(argv, **more)

    async def work(udisks, ctx):
        bare = Without(env=await ctx.env(), runs=[(UDISKSCTL, 1, "", BUSY)])
        with pytest.raises(VpcError, match="^It is still in use.$"):
            await drives.unmount(bare, {"id": "sda1"})
    run(UDisks, work)


@pytest.mark.parametrize("action", [drives.unmount, drives.eject, drives.poweroff])
def test_a_stick_that_takes_long_to_write_is_not_to_be_pulled_out(action):
    class Slow(FakeCtx):
        async def run(self, argv, timeout=20, **more):
            raise VpcError("timeout", f"systemd-run did not answer within {timeout:g} s.")

    async def work(udisks, ctx):
        with pytest.raises(VpcError, match="Do not pull it out") as late:
            await action(Slow(env=await ctx.env()), {"id": "sda1"})
        assert late.value.code == "timeout"
        assert not [c for c in udisks.calls if c[1] == "Eject"]
    run(UDisks, work)


# Bluetooth

def test_bluetooth_goes_on_also_without_rfkill(adapter):  # noqa: F811
    class Without(FakeCtx):
        async def run(self, argv, **more):
            raise VpcError("not_supported", "rfkill is not installed here.")

    async def work(bluez, ctx):
        bluez.objects[bluez.hci]["org.bluez.Adapter1"]["Powered"] = Variant("b", False)
        await bluetooth.power(Without(), {"on": True})
        assert bluez.adapter("Powered") is True
    with_bluez(work)


@pytest.mark.parametrize("words, said", [
    ("br-connection-page-timeout", "did not answer"), ("Host is down", "did not answer"),
    ("le-connection-abort-by-local", "did not answer"), ("br-connection-profile-unavailable", "cannot use"),
    ("Protocol not available", "cannot use"), ("br-connection-refused", "refused"),
    ("br-connection-aborted-by-remote", "refused"), ("br-connection-key-missing", "Forget it here"),
    ("br-connection-busy", "busy"), ("Operation already in progress", "busy"),
    ("br-connection-adapter-not-powered", "is off")])
def test_a_connection_that_fails_is_said_in_plain_words(adapter, words, said):  # noqa: F811
    class Words(BlueZ):
        def _handle(self, message):
            if message.member == "Connect":
                return type(message).new_error(message, "org.bluez.Error.Failed", words)
            return super()._handle(message)

    async def work(bluez, ctx):
        with pytest.raises(VpcError, match=said) as failed:
            await bluetooth.connect(ctx, {"address": HEADSET})
        assert "br-" not in failed.value.msg and "le-" not in failed.value.msg
    with_bluez(work, fake=Words)


@pytest.mark.parametrize("member, typed", [
    ("RequestPinCode", ""), ("RequestPinCode", "1" * 17), ("RequestPasskey", ""), ("RequestPasskey", "12a"),
    ("RequestPasskey", "1000000"), ("RequestPasskey", "\u00b2")])
def test_what_cannot_be_a_number_of_a_pairing_is_a_refusal(adapter, member, typed):  # noqa: F811
    async def work(bluez, ctx):
        await bluetooth.discoverable(ctx, {"on": True})
        asking = asyncio.ensure_future(bluez.bus.call(Message(
            destination=bluetooth.AGENT.on.unique_name, path=pairing.PATH, interface="org.bluez.Agent1", member=member,
            signature="o", body=[bluez.headset])))
        await until(lambda: ctx.sent)
        await bluetooth.answer(ctx, {"ask": ctx.sent[0]["ask"]["id"], "ok": True, "value": typed})
        assert (await asking).error_name == pairing.REJECTED
    with_bluez(work)


def test_a_switch_to_hidden_that_fails_leaves_no_agent_that_answers_for_the_desktop(adapter):  # noqa: F811
    async def work(bluez, ctx):
        await bluetooth.discoverable(ctx, {"on": True})
        bluez.fail["Set"] = "org.bluez.Error.Failed"
        with pytest.raises(VpcError):
            await bluetooth.discoverable(ctx, {"on": False})
        assert bluetooth.AGENT.on is None and "UnregisterAgent" in [c[1] for c in bluez.calls]
    with_bluez(work)


def test_a_device_of_a_second_adapter_is_not_mixed_in_and_is_forgotten_at_its_own(adapter):  # noqa: F811
    async def work(bluez, ctx):
        second = "/org/bluez/hci1"
        bluez.objects[second] = {"org.bluez.Adapter1": dict(bluez.objects[bluez.hci]["org.bluez.Adapter1"])}
        bluez.objects = {f"{second}/dev_BB_02": bluez.objects[bluez.headset]} | bluez.objects
        assert [d["address"] for d in (await bluetooth.read(ctx, {}))["devices"]].count(HEADSET) == 1
        await bluetooth.forget(ctx, {"address": HEADSET})
        assert [(c[0], c[2]) for c in bluez.calls if c[1] == "RemoveDevice"] == [(bluez.hci, [bluez.headset])]
    with_bluez(work)


# sound

class Ending(Server):
    """PipeWire is restarted between two questions: pulsectl then raises an error that is no PulseError."""

    def sink_list(self):
        raise LibPulse.CallError("pa_context_get_sink_info_list", (), None, "Bad state")


def test_a_sound_server_that_ends_in_the_middle_is_said_so_and_takes_no_other_device_with_it(monkeypatch):
    monkeypatch.setattr(sound, "OPEN", Ending)
    monkeypatch.setattr(bluetooth, "present", lambda: True)
    monkeypatch.setattr(camera, "devices", lambda: [])
    with pytest.raises(VpcError, match="sound system"):
        asyncio.run(sound.read(sound_ctx(), {}))
    assert asyncio.run(devices.caps(FakeCtx())) == {"bluetooth": True, "sound_out": False, "camera": False}


# media

def test_a_place_far_beyond_everything_is_no_error_of_the_program():
    async def work(player, ctx):
        face = player.objects["/org/mpris/MediaPlayer2"]["org.mpris.MediaPlayer2.Player"]
        del face["Metadata"].value["mpris:length"]                      # a radio station has no end
        await media.do(ctx, {"player": PLAYER, "op": "seek", "value": 2.0**63})
        assert [c[1] for c in player.calls if c[1] == "SetPosition"] == ["SetPosition"]
    run(Player, work)


# printers

def test_a_job_of_a_user_with_a_space_in_the_name_is_shown_and_can_be_cancelled():
    line = "%-23s %-13s %8.0f   %s\n" % ("IT4R-2-31", "Asha R 2", 1024 * 3, "Thu 24 Dec 2026 10:00:00")
    job, = printers.jobs(line)["IT4R-2"]
    assert job == {"id": "IT4R-2-31", "title": "IT4R-2-31", "user": "Asha R 2", "size": 3072}
    ctx = FakeCtx(runs=[(["lpstat", "-o"], line), (["cancel"], "")])
    asyncio.run(printers.cancel(ctx, {"job": "IT4R-2-31"}))
    assert ctx.ran[-1] == ["cancel", "IT4R-2-31"]


def test_a_queue_whose_name_would_be_read_as_an_option_is_not_handed_to_a_program():
    text = "printer -x is idle.  enabled since Thu Dec 10 12:33:15 2026\n"
    ctx = FakeCtx(runs=[(["lpstat", "-p", "-d"], text)])
    with pytest.raises(VpcError) as refused:
        asyncio.run(printers.remove(ctx, {"printer": "-x"}))
    assert refused.value.code == "not_found" and len(ctx.ran) == 1


def test_a_queue_that_holds_new_jobs_is_not_lost_and_resume_lets_them_go():
    text = ("printer Desk is holding new jobs.  enabled since Thu Dec 10 12:33:15 2026\n"
            "system default destination: Desk/draft\n")
    row, = printers.queues(text)
    assert (row["name"], row["state"], row["default"]) == ("Desk", "stopped", True) and "hold" in row["reason"]
    ctx = FakeCtx(runs=[(["lpstat", "-p", "-d"], text), *RUNS[3:]])
    asyncio.run(printers.resume(ctx, {"printer": "Desk"}))
    assert ctx.ran[-1] == ["/usr/sbin/cupsenable", "--release", "Desk"]
