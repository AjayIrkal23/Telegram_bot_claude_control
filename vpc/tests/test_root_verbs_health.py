"""The reads `smart` and `bmc` of contracts 8, from recorded answers."""

import asyncio
import struct
from types import SimpleNamespace

import pytest

from vpc.root.verbs import health
from vpc.tests.data.root_verbs.health import ANSWERS, page
from vpc.tests.fixtures.rootlab import browser, lab, refused, scenario, telegram  # noqa: F401


@pytest.fixture
def disks(tmp_path, monkeypatch):
    """Files in place of /dev/nvme0 and so on; their pages come by the name."""
    pages = {}
    monkeypatch.setattr(health, "DEV", str(tmp_path))

    def ioctl(file, code, command):
        name = file.name.rsplit("/", 1)[1]
        assert code == 0xC0484E41 and len(command) == 72
        if pages[name] is None:
            raise OSError(25, "no NVMe")
        opcode, nsid, address, length, cdw10 = health.fields(bytes(command))
        assert (opcode, nsid, length, cdw10) == (2, 0xFFFFFFFF, 512, 0x02 | 127 << 16)
        health.ctypes.memmove(address, pages[name], 512)
        return 0

    monkeypatch.setattr(health, "fcntl", SimpleNamespace(ioctl=ioctl))

    def add(name, data):
        pages[name] = data
        (tmp_path / name).touch()

    return add


@scenario
async def test_the_figures_of_every_disk(lab, disks):
    disks("nvme0", page())
    disks("nvme1", page(warning=4, spare=3, used=140, media=7))
    disks("nvme0n1", page())  # a drive on it, not the disk itself
    disks("nvme2", None)
    disks("sda", None)
    async with lab() as it:
        assert await it.op("read", what="smart") == [
            {"dev": "nvme0", "used_pct": 17, "spare_pct": 100, "media_errors": 0, "warning": False},
            {"dev": "nvme1", "used_pct": 140, "spare_pct": 3, "media_errors": 7, "warning": True},
        ]


@scenario
async def test_no_such_disk(lab, disks):
    async with lab() as it:
        assert await it.op("read", what="smart") == []


def test_the_command_has_the_kernels_layout():
    """struct nvme_passthru_cmd of <linux/nvme_ioctl.h>."""
    command = health.command(0x1122334455667788)
    assert len(command) == 72 and command[0] == 2
    assert struct.unpack_from("<I", command, 4) == (0xFFFFFFFF,)
    assert struct.unpack_from("<Q", command, 24) == (0x1122334455667788,)
    assert struct.unpack_from("<I", command, 36) == (512,)
    assert struct.unpack_from("<I", command, 40) == (0x007F0002,)


@pytest.fixture
def board(tmp_path, monkeypatch):
    monkeypatch.setattr(health, "BOARD", str(tmp_path / "ipmi0"))
    (tmp_path / "ipmi0").touch()
    return tmp_path / "ipmi0"


@scenario
async def test_girnis_board(lab, board):
    async with lab(shared=True, answers=ANSWERS) as it:
        seen = await it.op("read", what="bmc")
        assert seen == {
            "power_w": 510,
            "fans": [{"label": "CPU_FAN1", "rpm": 1540}, {"label": "FRNT_FAN1", "rpm": 3360}],
            "temps": [{"label": "CPU1 Temperature", "c": 45}],
        }
        assert it.argvs() == [answer["argv"] for answer in ANSWERS]


@scenario
async def test_it_is_asked_once_in_30_seconds_also_by_two_at_once(lab, board):
    async with lab(shared=True, answers=ANSWERS) as it:
        first, second = await asyncio.gather(it.op("read", what="bmc"), it.op("read", what="bmc"))
        assert first == second and len(it.argvs()) == 3
        it.pass_time(29)
        await it.op("read", what="bmc")
        assert len(it.argvs()) == 3
        it.pass_time(2)
        await it.op("read", what="bmc")
        assert len(it.argvs()) == 6


@scenario
async def test_a_failure_is_not_remembered(lab, board):
    fails = [{"argv": ["ipmitool", "dcmi"], "rc": 1, "err": "Could not open device\n"}]
    async with lab(shared=True, answers=fails) as it:
        await refused(it.op("read", what="bmc"), "failed")
        it.answer(ANSWERS)
        assert (await it.op("read", what="bmc"))["power_w"] == 510


@scenario
async def test_a_slow_board_is_not_asked_by_two_at_once(lab, board):
    """Each question makes it slower. After 30 s the first may still be on its way."""
    async with lab(shared=True) as it:
        begun, answered = [], asyncio.Event()

        async def run(argv, *_):
            begun.append(argv)
            await answered.wait()
            return 0, next(answer["out"] for answer in ANSWERS if answer["argv"] == argv), ""

        it.core.run = run
        waiting = []
        for _ in range(3):
            waiting.append(asyncio.ensure_future(it.op("read", what="bmc")))
            await asyncio.sleep(0.01)
            it.pass_time(31)
            it.core.clock.look()
        assert len(begun) == 1
        answered.set()
        assert {(await answer)["power_w"] for answer in waiting} == {510}


@scenario
async def test_a_pc_without_a_board(lab, board):
    board.unlink()
    async with lab(answers=ANSWERS) as it:
        await refused(it.op("read", what="bmc"), "not_supported")
        assert it.argvs() == []
