"""What the list of services may offer and how fast it follows a change: units that would take the PC or the desktop
down, a unit that was enabled or disabled just now, the words for one that systemd has not loaded."""
import asyncio
import json
import os

import pytest

from vpc.agent.system import services
from vpc.common.protocol import VpcError
from vpc.tests.data.system.fakes import FakeCtx

POWEROFF = "Id=systemd-poweroff.service\nSuccessAction=poweroff-force\nRequires=umount.target shutdown.target\n"
SUSPEND = "Id=systemd-suspend.service\nSuccessAction=none\nRequires=system.slice sleep.target\n"
EXIT = "Id=systemd-exit.service\nNames=systemd-exit.service\nLoadState=loaded\nSuccessAction=exit-force\n"
APACHE = ("Id=apache2.service\nSuccessAction=none\nRequires=system.slice sysinit.target\n"
          "Description=The Apache HTTP Server\n")
GONE = "Id=old.service\nSuccessAction=none\nDescription=old.service\n"


@pytest.fixture(autouse=True)
def folders(tmp_path, monkeypatch):
    (tmp_path / "units/multi-user.target.wants").mkdir(parents=True)
    (tmp_path / "mine/default.target.wants").mkdir(parents=True)
    monkeypatch.setattr(services, "FOLDERS", {"system": (str(tmp_path / "units"), str(tmp_path / "none")),
                                              "user": (str(tmp_path / "mine"),)})
    services.forget()
    return tmp_path


def ctx_for(files: dict, shown: str = "", pc="mercy", user=False) -> FakeCtx:
    """systemd with nothing loaded and these unit files; `files` may be changed later."""
    ctl = ["systemctl", *(["--user"] if user else [])]
    timers = json.dumps([{"unit": name, "next": 0, "last": 0} for name in files])
    ctx = FakeCtx(pc, runs=[([*ctl, "list-units"], "[]"), ([*ctl, "show"], shown), ([*ctl, "list-timers"], timers)])
    plain = ctx.run

    async def run(argv, stdin=None, timeout=20, env=None):
        if argv[len(ctl)] == "list-unit-files":
            ctx.ran.append(argv)
            return 0, json.dumps([{"unit_file": name, "state": state} for name, state in files.items()]), ""
        code, out, err = await plain(argv, stdin, timeout, env)
        if argv[len(ctl)] == "show":                        # as systemd does: only what was asked for
            asked = argv[argv.index("-p") + 1].split(",")
            out = "\n".join(line for line in out.split("\n") if not line or line.split("=", 1)[0] in asked)
        return code, out, err
    ctx.run = run
    return ctx


def rows(ctx, scope="system"):
    return {row["unit"]: row for row in asyncio.run(services.read(ctx, {"scope": scope}))["rows"]}


def test_a_service_that_switches_the_pc_off_offers_no_start():
    files = {"systemd-poweroff.service": "static", "systemd-suspend.service": "static", "apache2.service": "disabled"}
    found = rows(ctx_for(files, "\n".join((POWEROFF, SUSPEND, APACHE))))
    for unit in ("systemd-poweroff.service", "systemd-suspend.service"):
        assert found[unit]["protect"]["start"] == [
            "refuse", "That would switch mercy off or let it sleep. Use the page Power."], unit
        assert found[unit]["protect"]["restart"][0] == "refuse"
    assert "protect" not in found["apache2.service"]


@pytest.mark.parametrize("op", ["start", "restart"])
def test_svc_user_does_not_end_the_users_systemd_with_the_desktop_and_this_app(op):
    """`systemctl --user start systemd-exit.service` ends every program of the user, asked for by a plain button."""
    ctx = FakeCtx(runs=[(["systemctl", "--user", "show"], EXIT), (["systemctl", "--user", "--no-ask-password"], "")])
    with pytest.raises(VpcError) as error:
        asyncio.run(services.user_op(ctx, {"unit": "systemd-exit.service", "op": op}))
    assert error.value.code == "refused" and "this app run in it" in error.value.msg
    assert not ctx.commands("systemctl", "--user", "--no-ask-password")
    row = rows(ctx_for({"systemd-exit.service": "static"}, EXIT, user=True), "user")["systemd-exit.service"]
    assert row["protect"][op][0] == "refuse"


@pytest.mark.parametrize("unit", ["gnome-session-restart-dbus.service", "gnome-session-failed.service"])
@pytest.mark.parametrize("op", ["start", "restart"])
def test_a_part_of_the_desktop_session_is_not_started_by_hand(unit, op):
    """The first restarts D-Bus, the second ends the session when it stops; neither names a target, so the table of
    protected names has to hold them."""
    shown = f"Id={unit}\nNames={unit}\nLoadState=loaded\nSuccessAction=none\nRequires=basic.target\n"
    ctx = FakeCtx(runs=[(["systemctl", "--user", "show"], shown), (["systemctl", "--user", "--no-ask-password"], "")])
    with pytest.raises(VpcError) as error:
        asyncio.run(services.user_op(ctx, {"unit": unit, "op": op}))
    assert error.value.code == "refused" and error.value.msg == "Use Log out under Power."
    assert not ctx.commands("systemctl", "--user", "--no-ask-password")
    row = rows(ctx_for({unit: "static"}, shown, user=True), "user")[unit]
    assert row["protect"][op] == ["refuse", "Use Log out under Power."]


def test_a_step_of_going_to_sleep_offers_no_start():
    """`nvidia-suspend.service` freezes the graphics cards. It stands before systemd-suspend and pulls in no target."""
    shown = "\n".join((
        "Id=nvidia-suspend.service\nSuccessAction=none\nBefore=shutdown.target systemd-suspend.service\n",
        "Id=apache2.service\nSuccessAction=none\nBefore=shutdown.target multi-user.target\n"))
    found = rows(ctx_for({"nvidia-suspend.service": "enabled", "apache2.service": "enabled"}, shown, pc="girni"))
    assert found["nvidia-suspend.service"]["protect"]["start"] == [
        "refuse", "That would switch girni off or let it sleep. Use the page Power."]
    assert found["nvidia-suspend.service"]["protect"]["restart"][0] == "refuse"
    assert "start" not in found["apache2.service"].get("protect", {})


def test_what_systemd_starts_only_by_itself_has_no_button_for_it():
    shown = "\n".join(("Id=color.service\nSuccessAction=none\nRefuseManualStart=yes\nRefuseManualStop=yes\n",
                       "Id=tmpfiles.service\nSuccessAction=none\nRefuseManualStart=no\nRefuseManualStop=yes\n"))
    found = rows(ctx_for({"color.service": "static", "tmpfiles.service": "static"}, shown, user=True), "user")
    why = ["refuse", "systemd starts and stops this one only by itself."]
    assert found["color.service"]["protect"] == {op: why for op in ("start", "stop", "restart")}
    assert found["tmpfiles.service"]["protect"] == {op: why for op in ("stop", "restart")}


def test_a_unit_that_was_disabled_says_so_at_the_next_look(folders):
    files = {"apache2.service": "enabled"}
    ctx = ctx_for(files, APACHE)
    link = folders / "units/multi-user.target.wants/apache2.service"
    link.write_text("")
    assert rows(ctx)["apache2.service"]["enabled"] == "enabled"
    files["apache2.service"] = "disabled"
    assert rows(ctx)["apache2.service"]["enabled"] == "enabled"     # nothing says that something changed: 2 s of work
    link.unlink()                                                   # what `systemctl disable` does
    os.utime(link.parent, (5, 5))                                   # a coarse clock may give the same time twice
    assert rows(ctx)["apache2.service"]["enabled"] == "disabled"
    files["apache2.service"] = "masked"
    (folders / "units/apache2.service").symlink_to("/dev/null")     # and `mask`
    os.utime(folders / "units", (6, 6))
    assert rows(ctx)["apache2.service"]["enabled"] == "masked"


def test_a_timer_that_was_disabled_says_so_when_the_page_reads_again(folders):
    files = {"backup.timer": "enabled"}
    ctx = ctx_for(files)
    assert asyncio.run(services.timers(ctx, {}))["rows"][0]["enabled"] == "enabled"
    files["backup.timer"] = "disabled"
    os.utime(folders / "units/multi-user.target.wants", (5, 5))
    assert asyncio.run(services.timers(ctx, {}))["rows"][0]["enabled"] == "disabled"


def test_a_service_that_is_not_loaded_still_says_what_it_is():
    found = rows(ctx_for({"apache2.service": "disabled", "old.service": "disabled"}, "\n".join((APACHE, GONE))))
    assert found["apache2.service"]["desc"] == "The Apache HTTP Server" and found["old.service"]["desc"] == ""


def test_a_service_that_takes_long_to_stop_is_not_said_to_have_failed():
    ctx = FakeCtx(runs=[(["systemctl", "--user", "show"], "Id=a.service\nLoadState=loaded\n")])
    plain = ctx.run

    async def run(argv, stdin=None, timeout=20, env=None):
        if "--no-ask-password" in argv:
            raise VpcError("timeout", "systemctl did not answer within 90 s.")
        return await plain(argv, stdin, timeout, env)
    ctx.run = run
    with pytest.raises(VpcError) as error:
        asyncio.run(services.user_op(ctx, {"unit": "a.service", "op": "stop"}))
    assert error.value.code == "timeout" and "It goes on" in error.value.msg
