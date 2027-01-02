"""The figures that change slowly: `slow` (disks, sensors, health, board, Claude sessions) and `identity`."""
import asyncio
import types

import pytest

from vpc.agent.system import course, gpu, identity, slow, sysfs
from vpc.common.protocol import VpcError
from vpc.tests.data.system.fakes import FakeCtx, tree

GB = 1024**3


def vfs(blocks, bfree, bavail, size=4096):
    return types.SimpleNamespace(f_blocks=blocks, f_bfree=bfree, f_bavail=bavail, f_frsize=size)


MOUNTS = (
    "/dev/mapper/root / ext4 rw 0 0\n/dev/nvme0n1p2 /boot ext4 rw 0 0\n/dev/sda1 /media/My\\040Disk vfat rw 0 0\n"
    "/dev/mapper/root /var/snap/firefox ext4 rw 0 0\n/dev/loop3 /snap/core/1 squashfs ro 0 0\n"
    "overlay /var/lib/docker/overlay2/x/merged overlay rw 0 0\nserver:/x /mnt/nfs nfs rw 0 0\n"
    "tmpfs /run tmpfs rw 0 0\n")

PC = {
    "proc/meminfo": "MemTotal:       31457280 kB\n",
    "proc/uptime": "86400.55 1000.00\n",
    "sys/class/hwmon/hwmon3/name": "k10temp\n",
    "sys/class/hwmon/hwmon3/temp1_input": "41500\n",
    "sys/class/hwmon/hwmon3/temp1_label": "Tctl\n",
    "sys/class/hwmon/hwmon0/name": "nvme\n",
    "sys/class/hwmon/hwmon0/temp1_input": "35000\n",
    "sys/class/hwmon/hwmon0/temp1_label": "Composite\n",
}


@pytest.fixture
def box(tmp_path, monkeypatch):
    monkeypatch.setattr(sysfs, "PROC", str(tmp_path / "proc"))
    monkeypatch.setattr(sysfs, "SYS", str(tmp_path / "sys"))
    slow.forget()
    return tree(tmp_path, PC)


def test_only_real_disks_come_out_one_row_a_device_with_what_df_says(tmp_path, monkeypatch):
    monkeypatch.setattr(sysfs, "PROC", str(tree(tmp_path, {"mounts": MOUNTS})))
    answers = {"/": vfs(1000, 400, 350), "/boot": vfs(100, 50, 40), "/media/My Disk": vfs(10, 5, 5, 512)}
    disks = slow.disks(answers.__getitem__)
    assert [d["mount"] for d in disks] == ["/", "/boot", "/media/My Disk"]
    assert disks[0] == {"mount": "/", "fs": "ext4", "total": 1000 * 4096, "used": 600 * 4096, "avail": 350 * 4096}
    assert disks[2]["total"] == 5120


def test_a_disk_that_cannot_be_asked_is_left_out(tmp_path, monkeypatch):
    monkeypatch.setattr(sysfs, "PROC", str(tree(tmp_path, {
        "mounts": "/dev/sda1 /a ext4 rw 0 0\n/dev/sdb1 /b xfs rw 0 0\n"})))

    def statvfs(mount):
        if mount == "/a":
            raise OSError(5, "I/O error")
        return vfs(10, 5, 5)
    assert [d["mount"] for d in slow.disks(statvfs)] == ["/b"]


def test_slow_gathers_temperatures_fans_health_the_board_and_the_claude_panes(box, monkeypatch):
    tree(box, {"proc/mounts": "/dev/nvme0n1p2 / ext4 rw 0 0\n", "ipmi0": "",
               "sys/class/hwmon/hwmon9/name": "nct\n", "sys/class/hwmon/hwmon9/fan1_input": "900\n",
               "sys/class/hwmon/hwmon9/fan1_label": "CPU fan\n"})
    monkeypatch.setattr(slow, "BOARD", str(box / "ipmi0"))
    monkeypatch.setattr(slow, "statvfs", lambda mount: vfs(10, 5, 5))
    smart = [{"dev": "nvme0", "used_pct": 17, "spare_pct": 100, "media_errors": 0, "warning": False}]
    panes = "rc-app 0\nauth-login 0\nrc-site 0\nauth-github 0\nrc-old 1\n"
    ctx = FakeCtx(runs=[(["tmux", "-L", "claude-rc", "list-panes"], panes)], reads={
        "smart": smart, "bmc": {"power_w": 301, "fans": [{"label": "FRNT_FAN1", "rpm": 1200}],
                                "temps": [{"label": "CPU1 Temperature", "c": 55}]}})
    data = asyncio.run(slow.read(ctx, {}))
    assert data["claude_sessions"] == 2                        # no dead pane, no waiting login
    assert data["smart"] == smart and data["power_w"] == 301
    assert {"label": "CPU Tctl", "c": 41.5} in data["temps"] and {"label": "NVMe Composite", "c": 35.0} in data["temps"]
    assert {"label": "CPU1 Temperature", "c": 55} in data["temps"]
    assert {"label": "CPU fan", "rpm": 900} in data["fans"] and {"label": "FRNT_FAN1", "rpm": 1200} in data["fans"]
    asyncio.run(slow.read(ctx, {}))
    assert ctx.root.asked.count("smart") == 1                  # health every 10 minutes, not every 10 seconds


def test_slow_without_a_board_and_without_root_still_answers(box, monkeypatch):
    tree(box, {"proc/mounts": ""})
    monkeypatch.setattr(slow, "BOARD", str(box / "nothing"))
    ctx = FakeCtx(runs=[(["tmux", "-L", "claude-rc", "list-panes"], 1, "", "no server running")],
                  reads={"smart": VpcError("failed", "no")})
    data = asyncio.run(slow.read(ctx, {}))
    assert data["claude_sessions"] == 0 and data["smart"] == [] and "power_w" not in data
    assert ctx.root.asked == ["smart"]


def test_slow_asks_the_tmux_socket_of_the_bot_and_carries_the_course_of_the_processor(box, monkeypatch):
    tree(box, {"proc/mounts": ""})
    monkeypatch.setattr(slow, "BOARD", str(box / "nothing"))
    monkeypatch.setenv("CLAUDE_RC_SOCKET", "another")          # where the bot then has its sessions
    monkeypatch.setattr(course, "read", lambda: [1.0, 2.0])
    ctx = FakeCtx(runs=[(["tmux", "-L", "another", "list-panes"], "rc-app 0\n")], reads={"smart": []})
    data = asyncio.run(slow.read(ctx, {}))
    assert data["claude_sessions"] == 1 and data["course"] == [1.0, 2.0]


def test_identity_tells_what_the_pc_is(box, monkeypatch):
    tree(box, {"proc/cpuinfo": "model name\t: AMD Ryzen 7\nmodel name\t: AMD Ryzen 7\n",
               "reboot-required": "", "reboot-required.pkgs": "dbus\nlibc6\ndbus\n"})
    monkeypatch.setattr(identity, "REBOOT", str(box / "reboot-required"))
    monkeypatch.setattr(gpu, "names", lambda: ["RTX 3050", "AMD Radeon graphics"])
    data = asyncio.run(identity.read(FakeCtx(), {}))
    assert data["reboot_required"] == ["dbus", "libc6"]
    assert data["cpu"] == "AMD Ryzen 7" and data["gpus"] == ["RTX 3050", "AMD Radeon graphics"]
    assert data["ram_total"] == 30 * GB and data["threads"] >= 1 and data["kernel"] and data["os"]
    (box / "reboot-required.pkgs").unlink()
    assert asyncio.run(identity.read(FakeCtx(), {}))["reboot_required"] == ["the system"]
    (box / "reboot-required").unlink()
    assert asyncio.run(identity.read(FakeCtx(), {}))["reboot_required"] == []
