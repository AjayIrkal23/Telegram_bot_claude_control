"""Rules of the desktop that matter: what is read of the notifications, force quit of a protected program, the autostart
file, what sharing each PC can do, and that nothing of the desktop's text is put into a command as text."""
import asyncio
import json
import subprocess
from pathlib import Path

import pytest
from data.desktop.desktop import Desk, install
from test_agent_core_world import World

from vpc.agent.areas import desktop
from vpc.agent.context import VpcError
from vpc.agent.desktop import apps, notify, sharing, windows
from vpc.common import protect

RECORDED = (Path(__file__).parent / "data" / "desktop" / "monitor.jsonl").read_bytes().splitlines()


def test_each_notification_is_read_once_from_the_recorded_monitor():
    assert [notify.read_line(line) for line in RECORDED] == [
        ("a8app", "a8 title", "a8 body"), None, ("org.gnome.Calculator", "a8 gtk title", "a8 gtk body")]


@pytest.mark.parametrize("line", [b"", b"{", b"[]", b'{"member":"Notify","payload":{"data":[1]}}',
                                  b'{"member":"Other","payload":{"data":[]}}'])
def test_junk_on_the_monitor_is_nothing(line):
    assert notify.read_line(line) is None


def test_what_he_sends_to_the_pc_himself_does_not_come_back():
    line = json.loads(RECORDED[0])
    line["payload"]["data"][0] = "Docketrun Assist"
    assert notify.read_line(json.dumps(line).encode()) is None


@pytest.fixture
def desk(tmp_path, monkeypatch):
    made = Desk(tmp_path)
    install(monkeypatch, made)
    return made


def test_the_handler_itself_refuses_to_forward_on_a_shared_pc(tmp_path, monkeypatch):
    desk = Desk(tmp_path, shared=True, pc="girni", session="x11")
    install(monkeypatch, desk)
    with pytest.raises(VpcError) as error:
        asyncio.run(notify.forward(desk.ctx, {"on": True}))
    assert error.value.code == "refused" and "notify.forward" not in desk.ctx.prefs


def test_force_quit_ends_the_process_and_a_protected_one_needs_danger(desk, monkeypatch):
    program = subprocess.Popen(["sleep", "60"])
    desk.windows = [{"id": 5, "title": "x", "app": "a", "pid": program.pid, "monitor": 0, "focused": False,
                     "minimized": False}]
    verdict = {"value": ("danger", "The desktop needs it.")}
    monkeypatch.setattr(protect, "check_pid", lambda pid, pc: verdict["value"])

    async def run():
        async with World(areas={"desktop": desktop}) as world:
            world.root.answers["read"] = lambda message: {"wanted": []}
            b = await world.browser(unlocked=True)
            refused = await b.req("windows.force_quit", id=5)
            assert refused["code"] == "need_danger" and refused["extra"]["act"] == "proc.protected"
            assert refused["extra"]["args"]["pid"] == program.pid and refused["extra"]["args"]["sig"] == "kill"
            assert program.poll() is None
            assert (await b.req("windows.close", id=5))["ok"]           # closing only asks the program
            desk.windows = [{"id": 5, "title": "x", "app": "a", "pid": program.pid, "monitor": 0, "focused": False,
                             "minimized": False}]
            verdict["value"] = None
            assert (await b.req("windows.force_quit", id=5))["ok"]
    try:
        asyncio.run(run())
        assert program.wait(5) == -9
    finally:
        program.kill()
        program.wait()


def test_a_window_without_a_process_cannot_be_force_quit(desk):
    desk.windows = [{"id": 5, "title": "x", "app": "a", "pid": 0, "monitor": 0, "focused": False, "minimized": False}]
    with pytest.raises(VpcError) as error:
        asyncio.run(windows.force_quit(desk.ctx, {"id": 5}))
    assert error.value.code == "not_supported"


def autostart(desk, on):
    asyncio.run(apps.autostart(desk.ctx, {"id": "org.gnome.Calculator.desktop", "on": on}))
    return apps.autostarts(desk.env, "org.gnome.Calculator.desktop")


def test_start_at_login_writes_his_own_entry_and_never_deletes_it(desk):
    mine = desk.tmp / "config" / "autostart" / "org.gnome.Calculator.desktop"
    desk.env["XDG_CONFIG_DIRS"] = str(desk.tmp / "etc")
    assert autostart(desk, True) and "Exec=true" in mine.read_text()
    assert not autostart(desk, False) and "Hidden=true" in mine.read_text() and mine.exists()
    assert autostart(desk, True) and "Hidden" not in mine.read_text()


def test_start_at_login_of_an_app_that_the_system_starts(desk):
    system = desk.tmp / "etc" / "autostart"
    system.mkdir(parents=True)
    (system / "org.gnome.Calculator.desktop").write_text("[Desktop Entry]\nName=Calculator\nExec=sys\n")
    desk.env["XDG_CONFIG_DIRS"] = str(desk.tmp / "etc")
    mine = desk.tmp / "config" / "autostart" / "org.gnome.Calculator.desktop"
    assert autostart(desk, True) and not mine.exists()                 # it starts already
    assert not autostart(desk, False)
    assert "Exec=sys" in mine.read_text() and "Hidden=true" in mine.read_text()
    assert (system / "org.gnome.Calculator.desktop").read_text().count("Hidden") == 0


def test_an_app_that_is_started_lives_in_a_scope_of_its_own_and_gets_the_sessions_environment(desk, monkeypatch):
    seen = {}

    async def start(argv, env=None, **pipes):
        seen.update(argv=argv, env=env, pipes=pipes)
        return await asyncio.create_subprocess_exec("true")
    monkeypatch.setattr("vpc.agent.env.start", start)
    asyncio.run(apps.launch(desk.ctx, {"id": "org.gnome.Calculator.desktop", "paths": ["/a b/--x"]}))
    assert seen["argv"][:7] == ["systemd-run", "--user", "--scope", "--collect", "--quiet", "--slice=app.slice", "--"]
    assert seen["argv"][7:9] == ["gio", "launch"] and seen["argv"][-1] == "/a b/--x"
    assert seen["env"]["HOME"] == desk.env["HOME"]
    assert seen["pipes"]["stdout"] == asyncio.subprocess.DEVNULL


@pytest.mark.parametrize("session,service,refused", [("wayland", "vnc", True), ("x11", "vnc", False),
                                                     ("wayland", "rygel", False)])
def test_sharing_by_the_kind_of_session(tmp_path, monkeypatch, session, service, refused):
    desk = Desk(tmp_path, session=session)
    install(monkeypatch, desk)
    if refused:
        with pytest.raises(VpcError) as error:
            asyncio.run(sharing.sharing(desk.ctx, {"service": service, "on": True}))
        assert error.value.code == "not_supported" and desk.ran == []
    else:
        asyncio.run(sharing.sharing(desk.ctx, {"service": service, "on": False}))
        assert desk.ran[0][:2] == (["systemctl", "--user"] if service == "rygel" else ["grdctl", "vnc"])
