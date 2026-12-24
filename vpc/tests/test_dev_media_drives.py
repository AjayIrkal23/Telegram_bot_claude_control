"""Players (MPRIS) and drives (UDisks) against stand-ins on a bus of the test's own."""
import asyncio

import pytest
from vpc.agent.context import VpcError
from vpc.agent.devices import bus, drives, media
from vpc.tests.data.net_dev.dbusfake import Player, UDisks, private_bus
from vpc.tests.data.net_dev.fakes import FakeCtx

PLAYER = "org.mpris.MediaPlayer2.test"
UDISKSCTL = ["systemd-run", "--user", "--wait", "--pipe", "--collect", "-q", "udisksctl"]


def run(stand_in, work):
    with private_bus() as address:
        async def go():
            bus.SYSTEM = address
            async with stand_in(address) as service:
                ctx = FakeCtx(env={"DBUS_SESSION_BUS_ADDRESS": address}, runs=[(UDISKSCTL, "")])
                try:
                    return await work(service, ctx)
                finally:
                    bus.close()
        try:
            return asyncio.run(go())
        finally:
            bus.SYSTEM = None


def test_what_plays_is_listed_with_what_it_can():
    async def work(player, ctx):
        return await media.read(ctx, {})
    one = run(Player, work)["players"][0]
    assert one["name"] == "Test Player" and one["title"] == "<b>Song</b>" and one["artist"] == "A, B"
    assert (one["position_ms"], one["length_ms"], one["status"]) == (5000, 200000, "Playing")
    assert one["can"] == {"next": True, "previous": False, "seek": True, "pause": True}


def test_media_do_tells_the_player():
    async def work(player, ctx):
        await media.do(ctx, {"player": PLAYER, "op": "playpause"})
        await media.do(ctx, {"player": PLAYER, "op": "next"})
        await media.do(ctx, {"player": PLAYER, "op": "seek", "value": 60000})
        await media.do(ctx, {"player": PLAYER, "op": "seek", "value": 999999999})      # not past the end
        await media.do(ctx, {"player": PLAYER, "op": "volume", "value": 1.4})
        called = {(c[1], tuple(c[2])) for c in player.calls if c[1] in ("PlayPause", "Next", "SetPosition")}
        assert called == {("PlayPause", ()), ("Next", ()), ("SetPosition", ("/track/1", 60_000_000)),
                          ("SetPosition", ("/track/1", 200_000_000))}
        assert player.objects["/org/mpris/MediaPlayer2"]["org.mpris.MediaPlayer2.Player"]["Volume"].value == 1.0
        for args, code in (({"player": "org.mpris.MediaPlayer2.gone", "op": "stop"}, "not_found"),
                           ({"player": PLAYER, "op": "seek"}, "bad_args")):
            with pytest.raises(VpcError) as refused:
                await media.do(ctx, args)
            assert refused.value.code == code
    run(Player, work)


def test_drives_list_partitions_and_only_the_stick_can_be_acted_on():
    async def work(udisks, ctx):
        return await drives.read(ctx, {})
    rows = run(UDisks, work)["rows"]
    by_name = {r["name"]: r for r in rows}
    assert set(by_name) == {"STICK", "Stick sda2", "Disk nvme0n1p2", "Data sdb1"}      # no loop, no disk with a table
    assert by_name["STICK"]["mounted_at"] == "/media/mercy/STICK" and by_name["STICK"]["removable"]
    assert by_name["Stick sda2"]["locked"] and by_name["Stick sda2"]["fs"] == "crypto_LUKS"
    assert by_name["Disk nvme0n1p2"]["system"] and not by_name["Disk nvme0n1p2"]["removable"]
    assert [r["system"] for r in rows] == [False, False, True, True]        # what can be used comes first
    assert all(not key.startswith("_") for row in rows for key in row)


def test_mount_and_unmount_go_through_a_unit_of_the_user():
    async def work(udisks, ctx):
        with pytest.raises(VpcError, match="open already"):
            await drives.mount(ctx, {"id": "by-id-sda1"})
        await drives.unmount(ctx, {"id": "by-id-sda1"})
        assert ctx.ran[-1] == [*UDISKSCTL, "unmount", "--no-user-interaction", "-b", "/dev/sda1"]
    run(UDisks, work)
    run(lambda address: UDisks(address, mounted=False),
        lambda u, ctx: drives.mount(ctx, {"id": "sda1"}))


def test_eject_closes_first_then_takes_the_disc_out():
    async def work(udisks, ctx):
        await drives.eject(ctx, {"id": "by-id-sda1"})
        assert ctx.ran[-1][-4:] == ["unmount", "--no-user-interaction", "-b", "/dev/sda1"]
        assert [c[0] for c in udisks.calls if c[1] == "Eject"] == ["/org/freedesktop/UDisks2/drives/Stick"]
    run(UDisks, work)


def test_power_off_names_the_whole_disk():
    async def work(udisks, ctx):
        await drives.poweroff(ctx, {"id": "by-id-sda1"})
        assert ctx.ran[-1][-4:] == ["power-off", "--no-user-interaction", "-b", "/dev/sda"]
    run(UDisks, work)


@pytest.mark.parametrize("action", [drives.mount, drives.unmount, drives.eject, drives.poweroff])
def test_the_systems_disk_is_refused_by_every_action(action):
    async def work(udisks, ctx):
        for ident in ("by-id-nvme0n1p2", "nvme0n1p2", "by-id-sdb1"):
            with pytest.raises(VpcError) as refused:
                await action(ctx, {"id": ident})
            assert refused.value.code == "refused"
        with pytest.raises(VpcError):
            await action(ctx, {"id": "by-id-loop3"})
        assert not ctx.ran
    run(UDisks, work)


def test_a_busy_drive_says_who_holds_it():
    async def work(udisks, ctx):
        ctx.runs = [(UDISKSCTL, 1, "", "Error unmounting /dev/sda1: GDBus.Error:...DeviceBusy: target is busy\n"),
                    (["lsof"], 1, "p12\ncvim\np13\ncbash\n", "")]
        with pytest.raises(VpcError) as held:
            await drives.unmount(ctx, {"id": "sda1"})
        assert held.value.msg == "It is still in use by bash, vim."
    run(UDisks, work)
