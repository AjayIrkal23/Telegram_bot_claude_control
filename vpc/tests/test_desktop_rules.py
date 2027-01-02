"""Rules of the desktop that matter: what is read of the notifications, force quit of a protected program, the autostart
file, what sharing each PC can do, and that nothing of the desktop's text is put into a command as text."""
import asyncio
import json
import os
import subprocess
import threading
from pathlib import Path

import pytest
from data.desktop.desktop import Desk, install
from test_agent_core_world import World

from vpc.agent.areas import desktop
from vpc.agent.context import VpcError
from vpc.agent.desktop import apps, clipboard, color, notify, permissions, sharing, windows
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


def test_start_at_login_of_an_app_whose_system_entry_is_off_can_be_switched_on(desk):
    system = desk.tmp / "etc" / "autostart"
    system.mkdir(parents=True)
    (system / "org.gnome.Calculator.desktop").write_text("[Desktop Entry]\nName=Calculator\nExec=sys\nHidden=true\n")
    desk.env["XDG_CONFIG_DIRS"] = str(desk.tmp / "etc")
    assert autostart(desk, True)
    mine = desk.tmp / "config" / "autostart" / "org.gnome.Calculator.desktop"
    assert "Exec=sys" in mine.read_text() and "Hidden" not in mine.read_text()


def test_two_switches_of_start_at_login_at_once_both_succeed(desk, monkeypatch):
    """Two browsers, or a double tap: each writes a file of its own beside and renames it."""
    both_written = threading.Barrier(2, timeout=5)
    replace = os.replace

    def after_both(source, target):
        both_written.wait()
        replace(source, target)
    monkeypatch.setattr(os, "replace", after_both)

    async def go():
        args = {"id": "org.gnome.Calculator.desktop", "on": False}
        await asyncio.gather(apps.autostart(desk.ctx, args), apps.autostart(desk.ctx, args))
    asyncio.run(go())
    assert [one.name for one in (desk.tmp / "config" / "autostart").iterdir()] == ["org.gnome.Calculator.desktop"]


def test_a_full_disk_leaves_no_half_start_at_login_behind(desk, monkeypatch):
    def full(*_):
        raise OSError(28, "No space left on device")
    monkeypatch.setattr(os, "replace", full)
    with pytest.raises(VpcError) as error:
        asyncio.run(apps.autostart(desk.ctx, {"id": "org.gnome.Calculator.desktop", "on": False}))
    assert error.value.code == "failed"
    assert list((desk.tmp / "config" / "autostart").iterdir()) == []


@pytest.mark.parametrize("target", ["https://a.example/\n", "ftp://a.example", "http://a b", "relative/file", "/no/such"])
def test_open_takes_a_web_address_or_a_file_of_this_pc_and_nothing_else(desk, target):
    with pytest.raises(VpcError) as error:
        asyncio.run(apps.open_(desk.ctx, {"target": target}))
    assert error.value.code == "bad_args" and desk.ran == []


def test_a_copy_that_is_given_up_leaves_no_holder_of_the_clipboard(tmp_path, monkeypatch):
    """A page that goes away while the helper of X11 has not yet said that it has the text."""
    desk = Desk(tmp_path, session="x11")
    install(monkeypatch, desk)
    desk.env["DISPLAY"] = ":99"                             # the helper of this test opens none
    slow = tmp_path / "slow.py"
    slow.write_text("import time\ntime.sleep(60)\n")
    started, real = [], clipboard.programs.start

    async def recording(argv, env=None, **pipes):
        started.append(await real(argv, env, **pipes))
        return started[-1]
    monkeypatch.setattr(clipboard.programs, "start", recording)
    monkeypatch.setattr(clipboard, "HELD", str(slow))

    async def go():
        task = asyncio.ensure_future(clipboard.set_(desk.ctx, {"text": "x"}))
        for _ in range(100):
            if started:
                break
            await asyncio.sleep(0.05)
        await asyncio.sleep(0.2)
        task.cancel()
        with pytest.raises(asyncio.CancelledError):
            await task
        assert started[0].returncode is not None, "the holder still runs"
    asyncio.run(go())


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


def test_a_colour_profile_of_another_device_is_refused(desk):
    device = "/org/freedesktop/ColorManager/devices/one"
    with pytest.raises(VpcError) as error:
        asyncio.run(color.set_(desk.ctx, {"device": device, "profile": "/org/freedesktop/ColorManager/profiles/evil"}))
    assert error.value.code == "not_found" and not [argv for argv in desk.ran if "device-make-profile-default" in argv]
    mine = "/org/freedesktop/ColorManager/profiles/icc-bbb"
    asyncio.run(color.set_(desk.ctx, {"device": device, "profile": mine}))
    assert ["colormgr", "device-make-profile-default", device, mine] in desk.ran


def test_colour_management_is_switched_with_the_words_that_colormgr_reads(desk):
    device = "/org/freedesktop/ColorManager/devices/one"       # it takes "True" alone for on, and ends with 0 for any other
    for on in (False, True):
        asyncio.run(color.set_(desk.ctx, {"device": device, "enabled": on}))
    assert [argv[-1] for argv in desk.ran if "device-set-enabled" in argv] == ["False", "True"]


def test_a_snap_with_a_name_that_no_snap_has_is_not_asked_for(desk):
    """The name stands in a file that any program may have written into his folder."""
    for name in ("--help", "a b", "../x", "firefox\n"):
        desk.apps[1]["snap"] = name
        assert asyncio.run(permissions.permissions(desk.ctx, {"id": "firefox_firefox.desktop"}))["snap"] == []
    assert not [argv for argv in desk.ran if argv[0] == "snap"]


def test_nothing_is_watched_while_the_app_is_switched_off(desk):
    async def run():
        async with World(areas={"desktop": desktop}) as world:
            world.root.answers["read"] = lambda message: {"wanted": ["forward"]}
            world.app.prefs["notify.forward"] = True
            watcher = notify._watchers[world.app]
            assert await watcher._wanted() is True
            world.app.off = True
            assert await watcher._wanted() is False
    asyncio.run(run())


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
