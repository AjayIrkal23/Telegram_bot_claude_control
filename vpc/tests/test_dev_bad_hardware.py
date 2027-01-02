"""Drives, printers and the camera in the cases that go wrong. Stand-ins only: no disk, no printer, no picture."""
import asyncio
import os
import subprocess
import sys
from pathlib import Path

import pytest
from dbus_fast import Variant
from test_dev_media_drives import UDISKSCTL, run
from test_dev_printers_camera import JPEG, RUNS, snapshot
from vpc.agent.context import VpcError
from vpc.agent.devices import camera, drives, printers
from vpc.tests.data.net_dev.dbusfake import UDisks, _block
from vpc.tests.data.net_dev.fakes import FakeCtx

BASE = "/org/freedesktop/UDisks2"
FILES = "org.freedesktop.UDisks2.Filesystem"
REFUSED = ("Error: GDBus.Error:org.freedesktop.UDisks2.Error.NotAuthorizedCanObtain: "
           "Not authorized to perform operation\n")


class Opened(UDisks):
    """The stick's encrypted part has been unlocked: its inside is a device of its own, mounted. UDisks finds no drive
    behind such a device and therefore calls it one of the system (`update_hints` in its udiskslinuxblock.c)."""

    def __init__(self, address: str):
        super().__init__(address)
        self.objects[f"{BASE}/block_devices/sda2"]["org.freedesktop.UDisks2.Encrypted"]["CleartextDevice"] = Variant(
            "o", f"{BASE}/block_devices/dm_2d0")
        self.objects[f"{BASE}/block_devices/dm_2d0"] = {
            "org.freedesktop.UDisks2.Block": _block("/dev/dm-0", "/", IdLabel=("s", "SECRET"), HintSystem=("b", True),
                                                    CryptoBackingDevice=("o", f"{BASE}/block_devices/sda2")),
            FILES: {"MountPoints": Variant("aay", [b"/media/mercy/SECRET\0"])}}


def test_an_opened_encrypted_stick_is_one_row_and_is_locked_before_it_comes_out():
    async def work(udisks, ctx):
        rows = (await drives.read(ctx, {}))["rows"]
        assert "Stick sda2" not in [r["name"] for r in rows]                # its inside is the row
        inside = next(r for r in rows if r["name"] == "SECRET")
        assert inside["removable"] and not inside["locked"] and not inside["system"]
        await drives.eject(ctx, {"id": inside["id"]})
        return [(argv[len(UDISKSCTL)], argv[-1]) for argv in ctx.ran]
    done = run(Opened, work)
    assert done.index(("unmount", "/dev/dm-0")) < done.index(("lock", "/dev/sda2"))


def test_an_encrypted_part_that_cannot_be_locked_keeps_the_drive_in_and_says_why():
    async def work(udisks, ctx):
        ctx.runs = [(UDISKSCTL, ""), ([*UDISKSCTL, "lock"], 1, "", REFUSED)]
        with pytest.raises(VpcError, match="live screen"):
            await drives.eject(ctx, {"id": "by-id-sda1"})
        assert not [c for c in udisks.calls if c[1] == "Eject"]
    run(Opened, work)


def test_what_needs_the_administrator_is_said_in_words_he_can_act_on():
    async def work(udisks, ctx):
        ctx.runs = [(UDISKSCTL, 1, "", REFUSED)]
        with pytest.raises(VpcError, match="administrator.*live screen"):
            await drives.unmount(ctx, {"id": "sda1"})
    run(UDisks, work)


def test_two_drives_with_the_same_id_are_not_mistaken_for_each_other():
    class Twins(UDisks):
        def __init__(self, address):
            super().__init__(address, mounted=False)
            for node in ("sda1", "sda2"):
                self.objects[f"{BASE}/block_devices/{node}"]["org.freedesktop.UDisks2.Block"]["Id"] = Variant(
                    "s", "by-uuid-same")

    async def work(udisks, ctx):
        rows = (await drives.read(ctx, {}))["rows"]
        assert len({r["id"] for r in rows}) == len(rows)
        await drives.mount(ctx, {"id": next(r["id"] for r in rows if r["name"] == "STICK")})
        assert ctx.ran[-1][-1] == "/dev/sda1"
    run(Twins, work)


def test_a_drive_that_is_also_mounted_as_part_of_the_system_is_refused():
    class Home(UDisks):
        def __init__(self, address):
            super().__init__(address)
            self.objects[f"{BASE}/block_devices/sda1"][FILES]["MountPoints"] = Variant(
                "aay", [b"/media/mercy/STICK\0", b"/home\0"])

    async def work(udisks, ctx):
        with pytest.raises(VpcError) as refused:
            await drives.unmount(ctx, {"id": "sda1"})
        assert refused.value.code == "refused" and not ctx.ran
    run(Home, work)


def test_a_printing_system_that_does_not_answer_is_not_a_pc_without_a_printer():
    dead = FakeCtx(runs=[(["lpstat", "-p", "-d"], 1, "no system default destination\n",
                          "lpstat: Bad file descriptor\n"), (["lpstat", "-o"], ""), (["lpq"], "")])
    with pytest.raises(VpcError, match="printing system"):
        asyncio.run(printers.read(dead, {}))


def test_a_long_file_name_as_lpq_prints_it():
    line = "%-7s %-7.7s %-7d %-31.31s %.0f bytes" % ("active", "mercy", 12, "quarterly-report-of-the-plant-2026.pdf",
                                                     1024)
    assert printers.jobs("IT4R-12  mercy  1024\n", line)["IT4R"][0]["title"] == "quarterly-report-of-the-plant-2"


def test_a_login_in_the_reason_of_a_printer_is_not_shown():
    login = "EXAMPLE" + ":" + "EXAMPLE" + "@"                        # as CUPS writes it into a device address
    text = f"printer x disabled since now -\n\tCannot reach smb://{login}10.0.0.4/q and ipp://EXAMPLE@h/p\n"
    reason = printers.queues(text)[0]["reason"]
    assert reason == "Cannot reach smb://10.0.0.4/q and ipp://h/p"


@pytest.mark.parametrize("own, more", [("Default TVSE-raw sides=one-sided\n", [["lpoptions", "-d", "IT4R-2"]]),
                                       ("Dest IT4R sides=one-sided\n", [])])
def test_make_default_also_moves_a_default_of_the_users_own(tmp_path, monkeypatch, own, more):
    (tmp_path / "lpoptions").write_text(own)
    monkeypatch.setattr(printers, "USER_OPTIONS", str(tmp_path / "lpoptions"), raising=False)
    fake = FakeCtx(runs=[*RUNS, (["lpoptions"], "")])
    asyncio.run(printers.make_default(fake, {"printer": "IT4R-2"}))
    assert [argv for argv in fake.ran if argv[0] != "lpstat"] == [["/usr/sbin/lpadmin", "-d", "IT4R-2"], *more]


def test_a_stranger_on_the_port_of_face_guard_does_not_stand_in_for_the_camera():
    answer, ran = snapshot(FakeCtx(), face_guard=b"<html>another program</html>", grabbed=[JPEG])
    assert answer["jpeg"] and len(ran) == 1


def test_two_pictures_at_once_use_the_camera_one_after_the_other(monkeypatch):
    inside, most = [], []

    async def grab(argv):
        inside.append(1)
        most.append(len(inside))
        await asyncio.sleep(0.05)
        inside.pop()
        return JPEG
    monkeypatch.setattr(camera, "devices", lambda: [{"id": "cam0", "name": "Cam", "path": "/dev/video0"}])
    monkeypatch.setattr(camera, "grab", grab)
    monkeypatch.setattr(camera, "FACE_GUARD", "")

    async def go():
        return await asyncio.gather(*(camera.snapshot(FakeCtx(), {"id": "cam0"}) for _ in range(3)))
    assert len(asyncio.run(go())) == 3 and max(most) == 1


@pytest.mark.parametrize("url, asked", [("", ""), ("http://127.0.0.1:9", "http://127.0.0.1:9/api/snapshot.jpg?raw=1")])
def test_the_picture_asks_face_guard_where_the_rest_of_the_app_asks_it(url, asked):
    code = "from vpc.agent.devices import camera; print(camera.FACE_GUARD)"
    done = subprocess.run([sys.executable, "-B", "-c", code], capture_output=True, text=True, timeout=30,
                          env=os.environ | {"FACE_GUARD_URL": url, "PYTHONPATH": str(Path(__file__).parents[2])})
    assert done.stdout.strip() == asked, done.stderr
