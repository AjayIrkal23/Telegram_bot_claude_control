"""Sessions and users, and the power actions of the agent. loginctl and busctl only answer: no test locks, logs out,
switches a screen or a power mode, or sends a packet."""
import asyncio
import json

import pytest

from vpc.agent.system import impact, power, sessions, sysfs
from vpc.common.protocol import VpcError
from vpc.tests.data.system.fakes import FakeCtx, process

LIST = ["loginctl", "list-sessions", "--no-legend"]
DISPLAY = ["loginctl", "show-user"]
IDLE = ["busctl", "--user", "--json=short", "call", "org.gnome.Mutter.IdleMonitor"]


def show(ident, name, kind="x11", cls="user", locked="no", remote="no"):
    return (["loginctl", "show-session", ident],
            f"Id={ident}\nName={name}\nType={kind}\nState=active\nClass={cls}\nRemote={remote}\nLockedHint={locked}\n")


def seats(locked="no", display="2", idle=180_500, extra=()):
    listed = ("      1 1000 docketrun -     3669   manager -    no   -\n"           # as systemd 259 prints it
              "      2 1000 docketrun seat0 3770   user    tty2 no   -\n"
              "      9 1001 colleague -     4001   user    -    no   -\n")
    all_of_them = [show("1", "docketrun", "unspecified", cls="manager"), show("2", "docketrun", locked=locked),
                   show("9", "colleague", "tty", remote="yes")]
    return [(LIST, listed), *all_of_them,
            (["loginctl", "show-session", "1", "2", "9"], "\n".join(out for _, out in all_of_them)),
            (DISPLAY, display + "\n"), (IDLE, json.dumps({"type": "t", "data": [idle]})), *extra]


def test_sessions_say_who_is_there_locked_and_idle():
    rows = asyncio.run(sessions.read(FakeCtx(runs=seats(locked="yes")), {}))["rows"]
    assert rows == [
        {"id": "2", "user": "docketrun", "type": "x11", "state": "active", "remote": False, "locked": True,
         "idle_s": 180},
        {"id": "9", "user": "colleague", "type": "tty", "state": "active", "remote": True, "locked": False,
         "idle_s": None}]                                  # the manager's session is no one sitting there


def test_one_login_that_ends_between_the_questions_does_not_hide_the_others():
    said = "Failed to get path for session '9': No session '9' known\n"
    ctx = FakeCtx(runs=[
        (LIST, "2 1000 docketrun\n9 1001 colleague\n"), (DISPLAY, "\n"), show("2", "docketrun"),
        (["loginctl", "show-session", "2", "9"], 1, show("2", "docketrun")[1], said),
        (["loginctl", "show-session", "9"], 1, "", said)])
    assert [row["id"] for row in asyncio.run(sessions.read(ctx, {}))["rows"]] == ["2"]


def test_a_silent_logind_is_not_taken_for_an_empty_pc():
    ctx = FakeCtx("girni", runs=[(LIST, 1, "", "Failed to list sessions: Connection timed out\n")])
    with pytest.raises(VpcError) as error:
        asyncio.run(sessions.read(ctx, {}))
    assert error.value.msg == "girni did not say who is logged in."


def test_root_at_the_console_counts_as_logged_in_on_a_newer_systemd():
    ctx = FakeCtx(runs=[(LIST, "7 0 root\n"), (DISPLAY, "\n"), show("7", "root", "tty", cls="user-early")])
    assert [row["user"] for row in asyncio.run(sessions.read(ctx, {}))["rows"]] == ["root"]


def test_users_are_the_people_with_their_rights(monkeypatch):
    monkeypatch.setattr(sessions.os, "getuid", lambda: 1000)
    ctx = FakeCtx(runs=[
        (["getent", "passwd"], "root:x:0:0:root:/root:/bin/bash\nmercy:x:1000:1000:Ajay,,,:/home/mercy:/bin/zsh\n"
                               "guest:x:1001:1001::/home/guest:/bin/bash\nsnap:x:999:999::/x:/usr/sbin/nologin\n"
                               "nobody:x:65534:65534::/nonexistent:/usr/sbin/nologin\n"
                               "shut:x:1002:27::/h:/usr/sbin/nologin\n"),
        (["getent", "group", "sudo"], "sudo:x:27:mercy\n")])
    rows = asyncio.run(sessions.users(ctx, {}))["rows"]
    assert rows == [
        {"name": "mercy", "uid": 1000, "full": "Ajay", "admin": True, "shell": "/bin/zsh", "me": True},
        {"name": "guest", "uid": 1001, "full": "", "admin": False, "shell": "/bin/bash", "me": False},
        {"name": "shut", "uid": 1002, "full": "", "admin": True, "shell": "/usr/sbin/nologin", "me": False}]


def test_power_lock_locks_the_desktop_session_also_without_a_browser():
    ctx = FakeCtx(runs=seats(extra=[(["loginctl", "lock-session"], "")]))
    assert asyncio.run(power.lock(ctx, {})) is None
    assert ctx.ran[-1] == ["loginctl", "lock-session", "2"]


def test_nobody_logged_in_leaves_nothing_to_lock():
    for call in (power.lock, power.unlock, power.logout):
        ctx = FakeCtx(runs=seats(display=""))
        with pytest.raises(VpcError) as error:
            asyncio.run(call(ctx, {}))
        assert error.value.code == "not_supported"
        assert not ctx.commands("loginctl", "lock-session") and not ctx.commands("loginctl", "terminate-session")


@pytest.mark.parametrize("locked, changed", [("yes", True), ("no", False)])
def test_power_unlock_says_whether_it_changed_something(locked, changed):
    ctx = FakeCtx(runs=seats(locked=locked, extra=[(["loginctl", "unlock-session"], "")]))
    assert asyncio.run(power.unlock(ctx, {})) == {"changed": changed}
    assert ctx.commands("loginctl", "unlock-session") == ([["loginctl", "unlock-session", "2"]] if changed else [])


def test_power_logout_ends_the_desktop_session_only():
    ctx = FakeCtx(runs=seats(extra=[(["loginctl", "terminate-session"], "")]))
    asyncio.run(power.logout(ctx, {}))
    assert ctx.ran[-1] == ["loginctl", "terminate-session", "2"]


DISPLAY_CONFIG = ["busctl", "--user", "set-property", "org.gnome.Mutter.DisplayConfig",
                  "/org/gnome/Mutter/DisplayConfig", "org.gnome.Mutter.DisplayConfig", "PowerSaveMode", "i"]


def test_power_screen_off_and_screen_on_set_the_save_mode_of_mutter():
    ctx = FakeCtx(runs=[(["busctl"], "")])
    asyncio.run(power.screen_off(ctx, {}))
    asyncio.run(power.screen_on(ctx, {}))
    assert ctx.ran == [[*DISPLAY_CONFIG, "3"], [*DISPLAY_CONFIG, "0"]]
    assert all(env["DBUS_SESSION_BUS_ADDRESS"] for env in ctx.envs)


@pytest.mark.parametrize("call", [power.screen_off, power.screen_on])
def test_screens_without_a_desktop_say_that_nobody_is_logged_in(call):
    said = ("Failed to set property PowerSaveMode on interface org.gnome.Mutter.DisplayConfig: The name "
            "org.gnome.Mutter.DisplayConfig was not provided by any .service files\n")
    ctx = FakeCtx("girni", runs=[(["busctl"], 1, "", said)])
    with pytest.raises(VpcError) as error:
        asyncio.run(call(ctx, {}))
    assert (error.value.code, error.value.msg) == ("not_supported", "Nobody is logged in at the desktop of girni.")


def test_power_profile_sets_the_mode_and_says_when_it_may_not():
    ctx = FakeCtx(runs=[(["busctl"], "")])
    asyncio.run(power.profile(ctx, {"name": "power-saver"}))
    assert ctx.ran == [["busctl", "set-property", "net.hadess.PowerProfiles", "/net/hadess/PowerProfiles",
                        "net.hadess.PowerProfiles", "ActiveProfile", "s", "power-saver"]]
    denied = FakeCtx(runs=[(["busctl"], 1, "", "Failed to set property: Access denied\n")])
    with pytest.raises(VpcError) as error:
        asyncio.run(power.profile(denied, {"name": "performance"}))
    assert error.value.code == "failed" and "Access denied" in error.value.msg


# power.impact

@pytest.fixture
def girni(tmp_path, monkeypatch):
    monkeypatch.setattr(sysfs, "PROC", str(tmp_path / "proc"))
    process(tmp_path / "proc", 10, "DOCKET-Flask_Ap", ["DOCKET-Flask_Application-5001"])
    process(tmp_path / "proc", 11, "DOCKET-datauplo", ["DOCKET-dataupload-sendviolationdata"])
    process(tmp_path / "proc", 12, "bash", ["bash"])
    process(tmp_path / "proc", 13, "anydesk", ["/usr/bin/anydesk", "--service"])
    (tmp_path / "docker.pid").write_text("1")
    monkeypatch.setattr(impact.containers, "DOCKER_PID", str(tmp_path / "docker.pid"))
    monkeypatch.setattr(impact.unixhttp, "get_json", lambda *a, **k: [
        {"Names": ["/cvat_server"], "Labels": {"com.docker.compose.project": "cvat"}},
        {"Names": ["/dva_onair_psql"], "Labels": {}}, {"Names": ["/mine"], "Labels": {}}])


def impact_ctx(pc):
    def active(argv):
        return "".join("active\n" if unit in ("ollama.service", "pm2-docketrun.service") else "inactive\n"
                       for unit in argv[3:])
    ctx = FakeCtx(pc, runs=seats())
    real = ctx.run

    async def run(argv, **kwargs):
        if argv[:2] == ["systemctl", "is-active"]:
            ctx.ran.append(argv)
            return 3, active(argv), ""
        return await real(argv, **kwargs)
    ctx.run = run
    return ctx


def test_power_impact_names_what_colleagues_depend_on_and_who_is_there(girni):
    data = asyncio.run(impact.impact(impact_ctx("girni"), {}))
    names = [r["name"] for r in data["running"]]
    assert names == ["pm2-docketrun", "ollama", "cvat_server", "dva_onair_psql", "DOCKET-Flask_Application-5001",
                     "DOCKET-dataupload-sendviolationdata", "anydesk"]
    whys = {r["name"]: r["why"] for r in data["running"]}
    assert "licence app" in whys["DOCKET-Flask_Application-5001"] and "Counting" in whys["pm2-docketrun"]
    assert data["users"] == [{"user": "docketrun", "idle_s": 180}, {"user": "colleague", "idle_s": None}]


def test_power_impact_of_a_pc_that_is_not_shared_only_names_who_is_there(girni):
    ctx = impact_ctx("mercy")
    data = asyncio.run(impact.impact(ctx, {}))
    assert data["running"] == [] and data["users"] and not ctx.commands("systemctl")


# power.wake

ADDRESSES = json.dumps([
    {"ifname": "lo", "addr_info": [{"local": "127.0.0.1"}]},
    {"ifname": "enp1", "addr_info": [{"local": "192.168.29.12", "broadcast": "192.168.29.255"}]},
    {"ifname": "docker0", "addr_info": [{"local": "172.17.0.1", "broadcast": "172.17.255.255"}]}])


def test_power_wake_sends_102_bytes_with_the_address_of_the_settings(tmp_path, monkeypatch):
    monkeypatch.setattr(sysfs, "SYS", str(tmp_path))
    (tmp_path / "class/net/enp1/device").mkdir(parents=True)
    (tmp_path / "class/net/enp1/device/x").write_text("")
    (tmp_path / "class/net/docker0").mkdir(parents=True)
    sent = []
    monkeypatch.setattr(impact, "send", lambda packet, address: sent.append((packet, address)))
    ctx = FakeCtx(config={"wake": {"girni": "04:42:1a:1b:a6:0c"}}, runs=[(["ip", "-j"], ADDRESSES)])
    assert asyncio.run(impact.wake(ctx, {"name": "girni"})) is None
    [(packet, address)] = sent
    assert address == "192.168.29.255" and len(packet) == 102
    assert packet == b"\xff" * 6 + bytes.fromhex("04421a1ba60c") * 16


def test_power_wake_refuses_a_name_that_the_settings_do_not_have(monkeypatch):
    sent = []
    monkeypatch.setattr(impact, "send", lambda *a: sent.append(a))
    ctx = FakeCtx(config={"wake": {"girni": "04:42:1a:1b:a6:0c"}})
    with pytest.raises(VpcError) as error:
        asyncio.run(impact.wake(ctx, {"name": "rohit"}))
    assert error.value.code == "not_found" and not sent and not ctx.ran


@pytest.mark.parametrize("address", ["04:42:1a:1b:a6", "the desktop", 4])
def test_power_wake_says_when_the_address_in_the_settings_is_wrong(address, monkeypatch):
    sent = []
    monkeypatch.setattr(impact, "send", lambda *a: sent.append(a))
    ctx = FakeCtx("girni", config={"wake": {"mercy": address}})
    with pytest.raises(VpcError) as error:
        asyncio.run(impact.wake(ctx, {"name": "mercy"}))
    assert error.value.code == "failed" and "settings of girni is wrong" in error.value.msg and not sent


def test_a_login_that_is_over_is_not_listed_but_still_counts_for_a_restart():
    """logind keeps a session "closing" while something it started still runs: nobody is there, a restart ends it."""
    over = show("7", "colleague", "tty", remote="yes")[1].replace("State=active", "State=closing")
    ctx = FakeCtx("mercy", runs=[(LIST, "  7 1001 colleague -  4001 user - no -\n"), (DISPLAY, "\n"),
                                 (["loginctl", "show-session", "7"], over)])
    assert asyncio.run(sessions.read(ctx, {}))["rows"] == []
    assert asyncio.run(impact.impact(ctx, {}))["users"] == [{"user": "colleague", "idle_s": None}]


def test_a_pc_without_power_modes_says_so():
    said = ("Failed to set property ActiveProfile on interface net.hadess.PowerProfiles: The name "
            "net.hadess.PowerProfiles was not provided by any .service files\n")
    with pytest.raises(VpcError) as error:
        asyncio.run(power.profile(FakeCtx("girni", runs=[(["busctl"], 1, "", said)]), {"name": "performance"}))
    assert error.value.code == "not_supported" and error.value.msg == "girni has no power modes."
