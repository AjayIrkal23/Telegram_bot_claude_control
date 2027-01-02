"""Rules of the area that nothing else would miss: each was taken out once and every other test still passed."""
import asyncio
import subprocess

import pytest

from vpc.agent.areas import system
from vpc.agent.system import containers, journal, packages, pm2, power, procinfo, services, signals, updates
from vpc.common import protect
from vpc.common.protocol import VpcError
from vpc.tests.data.system.fakes import FakeCtx

USER = ["systemctl", "--user"]


def refused(call) -> VpcError:
    with pytest.raises(VpcError) as error:
        asyncio.run(call)
    return error.value


@pytest.fixture
def child():
    program = subprocess.Popen(["/usr/bin/sleep", "60"])
    yield program
    program.kill()
    program.wait()


def test_a_signal_never_goes_by_the_number_alone(child, monkeypatch):
    """The look at what is protected takes a while. A program that ends meanwhile leaves its number to another one."""
    args = {"pid": child.pid, "start": signals.started(child.pid), "sig": "kill"}

    def slow(pid, pc):
        child.kill()
        child.wait()
        monkeypatch.setattr(signals.os, "kill", lambda *_: pytest.fail("a signal by number"))
    monkeypatch.setattr(protect, "check_pid", slow)
    assert refused(signals.signal_(FakeCtx(), args)).code == "not_found"


@pytest.mark.parametrize("unit", ["x.service.target", "x.service\n", "x.service poweroff.target", "x.service;reboot"])
def test_only_a_whole_name_is_a_unit(unit):
    ctx = FakeCtx()
    assert refused(services.user_op(ctx, {"unit": unit, "op": "start"})).code == "bad_args" and not ctx.ran


def test_a_user_service_that_colleagues_depend_on_is_refused():
    """There is no protected action for a user service, so what would ask elsewhere is a no here."""
    ctx = FakeCtx("girni", runs=[([*USER, "show"], "Id=rustdesk.service\nLoadState=loaded\n")])
    error = refused(services.user_op(ctx, {"unit": "rustdesk.service", "op": "stop"}))
    assert error.code == "refused" and "colleagues" in error.msg.lower()
    assert not ctx.commands(*USER, "--no-ask-password")


def test_a_login_at_the_place_where_a_long_command_line_is_cut_stays_hidden():
    argv = ["curl", "x" * (procinfo._CMD - 30), "https://user:hunter2hunter2@example.org/"]
    assert "hunter2" in " ".join(argv)[:procinfo._CMD]
    assert "hunter2" not in procinfo.command({"argv": argv})


def test_what_pm2_says_when_it_fails_is_masked(monkeypatch):
    monkeypatch.setattr(pm2, "daemon_env", lambda: {"PATH": "/usr/bin"})
    ctx = FakeCtx(runs=[(["pm2", "jlist"], '[{"pm_id": 0, "name": "api"}]'),
                        (["pm2", "restart"], 1, "", "[PM2][ERROR] api --password hunter2\n")])
    error = refused(pm2.op(ctx, {"id": 0, "name": "api", "op": "restart"}))
    assert error.code == "failed" and "PM2" in error.msg and "hunter2" not in error.msg


def test_what_journalctl_says_when_it_fails_is_masked():
    ctx = FakeCtx(runs=[(["journalctl"], 1, "", "Failed --password hunter2\n")])
    error = refused(journal.run(ctx, {"follow": False}, None))
    assert error.code == "failed" and "Failed" in error.msg and "hunter2" not in error.msg


def test_what_a_dying_follow_says_is_masked(tmp_path, monkeypatch):
    script = tmp_path / "journalctl"
    script.write_text("#!/bin/sh\necho 'Failed --password hunter2' >&2\nexit 1\n")
    script.chmod(0o755)
    monkeypatch.setattr(journal, "JOURNALCTL", [str(script)])
    monkeypatch.setattr(journal, "AGAIN", 0.0)

    async def emit(data):
        pass
    error = refused(journal.run(FakeCtx(), {"follow": True}, emit))
    assert error.code == "failed" and "Failed" in error.msg and "hunter2" not in error.msg


def test_what_apt_and_the_desktop_say_when_they_fail_is_masked():
    ctx = FakeCtx(runs=[(["apt-get"], 100, "", "E: Failed https://me:hunter2@example.org/ubuntu\n"),
                        (["busctl"], 1, "", "Failed --password hunter2\n")])
    for call in (updates._dry_run(ctx, ()), power.profile(ctx, {"name": "balanced"}), power.screen_off(ctx, {})):
        error = refused(call)
        assert error.code == "failed" and "Failed" in error.msg and "hunter2" not in error.msg


def test_without_the_list_of_packages_no_name_reaches_apt_and_none_is_said_to_be_missing():
    ctx = FakeCtx(runs=[(["apt-cache"], 100, "", "E: The package cache file is corrupted\n")])
    error = refused(packages.simulate(ctx, {"op": "remove", "names": ["htop"]}))
    assert error.code == "failed" and error.msg == "apt could not say which packages there are."
    assert ctx.ran == [["apt-cache", "pkgnames"]]


def test_a_beginning_that_two_containers_share_is_none_of_them(monkeypatch):
    monkeypatch.setattr(containers, "_listed", lambda pc: [{"Id": "a" * 12 + "b" * 52}, {"Id": "a" * 12 + "c" * 52}])
    assert refused(containers.logs(FakeCtx(), {"id": "a" * 12}, None)).code == "not_found"


def test_a_stopped_docker_is_not_offered_though_its_socket_is_there(tmp_path, monkeypatch):
    (tmp_path / "docker.sock").write_text("")
    monkeypatch.setattr(containers, "SOCKET", str(tmp_path / "docker.sock"))
    monkeypatch.setattr(containers, "DOCKER_PID", str(tmp_path / "docker.pid"))
    assert asyncio.run(system.caps(FakeCtx()))["docker"] is False
    (tmp_path / "docker.pid").write_text("1")
    assert asyncio.run(system.caps(FakeCtx()))["docker"] is True
