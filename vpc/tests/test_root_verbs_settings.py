"""sys.*: one fixed command each; nothing that only somebody at a shared PC could undo."""

import asyncio
import base64
import os
import time

import pytest

from vpc.root.verbs import settings
from vpc.tests.fixtures.rootlab import PIN, browser, lab, refused, scenario, telegram  # noqa: F401

SHARED = "Only somebody at girni could undo this."


def runs(it) -> list[list[str]]:
    return [argv for argv in it.argvs() if argv[:2] != ["systemctl", "show"] and argv != ZONES["argv"]]


ZONES = {"argv": ["timedatectl", "list-timezones"], "out": "Africa/Abidjan\nAsia/Kolkata\nEurope/Berlin\nUTC\n"}


@pytest.fixture
def written(monkeypatch):
    """What is written to files of the system: in test mode only the paths are written down."""
    seen = {}

    def watch(it):
        def restore(path, b64, mode):
            seen[path] = (base64.b64decode(b64).decode(), mode)

        it.core.runner.restore = restore
        return seen

    return watch


@pytest.mark.parametrize("on, word", [(True, "true"), (False, "false")])
@scenario
async def test_one_command_each(lab, on, word):
    async with lab() as it:
        for act in ("sys.ntp", "sys.autologin", "sys.connectivity_check"):
            await it.verb(act, {"on": on})
        accounts, nm = "org.freedesktop.Accounts", "org.freedesktop.NetworkManager"
        assert it.argvs() == [
            ["timedatectl", "set-ntp", word],
            ["busctl", "call", accounts, f"/org/freedesktop/Accounts/User{it.core.config.uid}"]
            + [f"{accounts}.User", "SetAutomaticLogin", "b", word],
            ["busctl", "set-property", nm, "/org/freedesktop/NetworkManager", nm]
            + ["ConnectivityCheckEnabled", "b", word],
        ]


@scenario
async def test_name(lab):
    async with lab() as it:
        await it.verb("sys.hostname", {"pretty": "Mercy's -- PC"})
        assert it.argvs() == [["hostnamectl", "set-hostname", "--pretty", "--", "Mercy's -- PC"]]
        for wrong in ("", "  ", "a\nb", "a\x1b[2J"):
            await refused(it.verb("sys.hostname", {"pretty": wrong}), "bad_args")
        assert len(it.argvs()) == 1


@scenario
async def test_zone(lab):
    async with lab(answers=[ZONES]) as it:
        await it.verb("sys.timezone", {"zone": "Asia/Kolkata"})
        assert runs(it) == [["timedatectl", "set-timezone", "--", "Asia/Kolkata"]]
        for wrong in ("", "Asia", "asia/kolkata", "../../etc/passwd", "--help", "UTC\n"):
            await refused(it.verb("sys.timezone", {"zone": wrong}), "bad_args")
        assert len(runs(it)) == 1


@pytest.mark.parametrize(
    "act, args",
    [
        ("sys.ntp", {"on": True}),
        ("sys.ntp", {"on": False}),
        ("sys.time", {"iso": "2026-12-23T10:00:00+05:30"}),
        ("sys.timezone", {"zone": "UTC"}),
        ("sys.ssh", {"on": True}),
        ("sys.ssh", {"on": False}),
    ],
)
@scenario
async def test_a_shared_pc_keeps_its_clock_and_its_ssh(lab, act, args):
    async with lab(shared=True, answers=[ZONES]) as it:
        phone = await it.ready()
        error = await refused(phone.act(act, args, seal=phone.seal(pin=PIN)), "refused")
        assert error.msg == SHARED and [a for a in it.argvs() if a[0] != "busctl"] == []


# ssh

UBUNTU_26 = """Id=ssh.service
LoadState=loaded
Conflicts=shutdown.target

Id=ssh.socket
LoadState=loaded
Conflicts=shutdown.target
"""


def ssh(text) -> list[dict]:
    return [{"argv": ["systemctl", "show"], "out": text}]


@scenario
async def test_ssh_with_its_socket(lab):
    async with lab(answers=ssh(UBUNTU_26)) as it:
        await it.verb("sys.ssh", {"on": False})
        await it.verb("sys.ssh", {"on": True})
        assert runs(it) == [
            ["systemctl", "disable", "--now", "--", "ssh.service", "ssh.socket"],
            ["systemctl", "enable", "--now", "--", "ssh.service", "ssh.socket"],
        ]


@scenario
async def test_where_the_socket_would_end_the_service(lab):
    """Ubuntu 22.04: ssh.socket conflicts with ssh.service, so only one of them is switched on. Off means both."""
    async with lab(answers=ssh(UBUNTU_26.replace("target\n\n", "target\n\n", 1)[:-1] + " ssh.service\n")) as it:
        await it.verb("sys.ssh", {"on": True})
        await it.verb("sys.ssh", {"on": False})
        assert runs(it) == [
            ["systemctl", "enable", "--now", "--", "ssh.service"],
            ["systemctl", "disable", "--now", "--", "ssh.service", "ssh.socket"],
        ]


@scenario
async def test_no_ssh_on_this_pc(lab):
    async with lab(answers=ssh(UBUNTU_26.replace("loaded", "not-found"))) as it:
        await refused(it.verb("sys.ssh", {"on": True}), "not_supported")
        assert runs(it) == []


# automatic updates


@pytest.fixture
def periodic(tmp_path, monkeypatch):
    path = tmp_path / "20auto-upgrades"
    monkeypatch.setattr(settings, "PERIODIC", str(path))
    monkeypatch.setattr(settings, "UPGRADER", "/bin/sh")
    # where a test really writes, apt reads that file instead of what this PC has set
    monkeypatch.setattr(settings, "EFFECTIVE", ["apt-config", "-c", str(path), *settings.EFFECTIVE[1:]])
    return path


ON = 'APT::Periodic::Update-Package-Lists "1";\nAPT::Periodic::Unattended-Upgrade "1";\n'


@scenario
async def test_automatic_updates_on_and_off(lab, periodic, written):
    async with lab() as it:
        seen = written(it)
        periodic.write_text("// his own note\n" + ON)
        await it.verb("sys.auto_updates", {"on": False})
        assert seen.pop(str(periodic)) == ("// his own note\n" + ON.replace('Upgrade "1"', 'Upgrade "0"'), 0o644)
        periodic.write_text(ON.replace("1", "0"))
        await it.verb("sys.auto_updates", {"on": True})
        assert seen.pop(str(periodic)) == (ON, 0o644)
        periodic.unlink()
        await it.verb("sys.auto_updates", {"on": True})
        assert seen.pop(str(periodic)) == (ON, 0o644)


@scenario
async def test_a_last_line_without_an_end_does_not_swallow_the_setting(lab, periodic, written):
    """Behind a note the added line would be part of the note, and nothing would change."""
    periodic.write_text("// his own note")
    async with lab() as it:
        seen = written(it)
        await it.verb("sys.auto_updates", {"on": False})
    assert seen[str(periodic)][0] == '// his own note\nAPT::Periodic::Unattended-Upgrade "0";\n'


@scenario
async def test_two_devices_switch_the_updates_at_once(lab, periodic, monkeypatch):
    """The file is written beside and renamed: a second writer must not take the first one's file from under it."""
    periodic.write_text(ON)
    monkeypatch.setattr(os, "fsync", lambda fd: time.sleep(0.05))
    async with lab(record=False) as it:
        await asyncio.gather(*(it.verb("sys.auto_updates", {"on": on}) for on in (True, False)))
    assert periodic.read_text() in (ON, ON.replace('Upgrade "1"', 'Upgrade "0"'))


@scenario
async def test_in_test_mode_the_file_stays(lab, periodic):
    periodic.write_text(ON)
    async with lab() as it:
        await it.verb("sys.auto_updates", {"on": False})
    assert periodic.read_text() == ON


@scenario
async def test_automatic_updates_that_this_pc_cannot_do(lab, periodic, monkeypatch, written):
    monkeypatch.setattr(settings, "UPGRADER", "/usr/bin/no-such-program")
    async with lab() as it:
        seen = written(it)
        await refused(it.verb("sys.auto_updates", {"on": True}), "not_supported")
        await it.verb("sys.auto_updates", {"on": False})
        assert list(seen) == [str(periodic)]


@scenario
async def test_automatic_updates_on_a_shared_pc(lab, periodic, written):
    async with lab(shared=True) as it:
        phone, seen = await it.ready(), written(it)
        await refused(phone.act("sys.auto_updates", {"on": True}), "need_pin")
        await phone.act("sys.auto_updates", {"on": True}, seal=phone.seal(pin=PIN))
        assert list(seen) == [str(periodic)]
    async with lab(shared=True, switches={"updates": "list_only"}) as it:
        phone, seen = await it.ready(), written(it)
        await refused(phone.act("sys.auto_updates", {"on": True}, seal=phone.seal(pin=PIN)), "refused")


# problem reports


@pytest.mark.parametrize(
    "value, calls",
    [
        ("never", [("SetAutomaticallyReportCrashes", "false"), ("SetReportCrashes", "false")]),
        ("ask", [("SetAutomaticallyReportCrashes", "false"), ("SetReportCrashes", "true")]),
        ("auto", [("SetReportCrashes", "true"), ("SetAutomaticallyReportCrashes", "true")]),
    ],
)
@scenario
async def test_problem_reports(lab, value, calls):
    name = "com.ubuntu.WhoopsiePreferences"
    async with lab() as it:
        await it.verb("sys.report_problems", {"value": value})
        assert it.argvs() == [
            ["busctl", "call", name, "/com/ubuntu/WhoopsiePreferences", name, method, "b", word]
            for method, word in calls
        ]
