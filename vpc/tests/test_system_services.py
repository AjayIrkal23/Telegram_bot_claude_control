"""The topics `services` and `timers` and the action `svc.user`, against a systemctl that only answers."""
import asyncio
import json

import pytest

from vpc.agent.system import services, sysfs
from vpc.common.protocol import VpcError
from vpc.tests.data.system.fakes import FakeCtx, tree


def units(*rows):
    return json.dumps([{"unit": u, "load": "loaded", "active": a, "sub": s, "description": d} for u, a, s, d in rows])


def unit_files(*pairs):
    return json.dumps([{"unit_file": u, "state": s, "preset": None} for u, s in pairs])


def show(*blocks):
    return "\n\n".join("\n".join(f"{k}={v}" for k, v in block.items()) for block in blocks) + "\n"


def stops(unit, **more):
    return {"Id": unit, "RequiredBy": "", "RequisiteOf": "", "BoundBy": "", "ConsistsOf": "", "PropagatesStopTo": ""} \
        | more


LIST = ["systemctl", "list-units", "--type=service", "--all", "--output=json"]
FAILED = ["systemctl", "list-units", "--type=service", "--state=failed", "--output=json"]
FILES = ["systemctl", "list-unit-files", "--type=service", "--output=json"]
SHOW = ["systemctl", "show", "-p"]
SYSTEM = units(("ssh.service", "active", "running", "OpenBSD Secure Shell server"),
               ("postgresql.service", "active", "exited", "PostgreSQL RDBMS"),
               ("postgresql@16-main.service", "active", "running", "PostgreSQL Cluster 16-main"),
               ("apport-autoreport.service", "failed", "failed", "Process error reports"),
               ("NetworkManager.service", "active", "running", "Network Manager"),
               ("cron.service", "active", "running", "Regular background program processing daemon"))
UNIT_FILES = unit_files(("ssh.service", "enabled"), ("cron.service", "enabled"), ("getty@.service", "enabled"),
                        ("sshd.service", "alias"), ("apache2.service", "disabled"), ("cvat.service", "masked"),
                        ("NetworkManager.service", "enabled"), ("apport-autoreport.service", "static"),
                        ("postgresql.service", "enabled"))
FACTS = show(stops("ssh.service", Restart="on-failure", ControlGroup="/system.slice/ssh.service"),
             stops("postgresql.service", ConsistsOf="postgresql@16-main.service", Restart="no", ControlGroup=""),
             stops("postgresql@16-main.service", Restart="no",
                   ControlGroup="/system.slice/system-postgresql.slice/postgresql@16-main.service"),
             stops("cron.service", Restart="on-failure", ControlGroup="/system.slice/cron.service"))


def ctx_for(pc="girni", runs=()):
    return FakeCtx(pc, runs=[(LIST, SYSTEM), (FAILED, units(("apport-autoreport.service", "failed", "failed", "x"))),
                             (FILES, UNIT_FILES), (SHOW, FACTS), *runs])


@pytest.fixture(autouse=True)
def clean(tmp_path, monkeypatch):
    monkeypatch.setattr(services, "FOLDERS", {"system": (str(tmp_path / "units"),), "user": (str(tmp_path / "mine"),)})
    monkeypatch.setattr(sysfs, "SYS", str(tree(tmp_path, {
        "fs/cgroup/system.slice/ssh.service/memory.current": "4096000\n",
        "fs/cgroup/system.slice/system-postgresql.slice/postgresql@16-main.service/memory.current": "900\n"})))
    services.forget()


def read(ctx, **args):
    return asyncio.run(services.read(ctx, args))


def by_unit(data):
    return {row["unit"]: row for row in data["rows"]}


def test_services_come_with_state_enabled_memory_and_failed_ones_first():
    data = read(ctx_for(), scope="system")
    rows = by_unit(data)
    assert data["failed"] == 1 and data["rows"][0]["unit"] == "apport-autoreport.service"
    assert rows["ssh.service"] == {"unit": "ssh.service", "desc": "OpenBSD Secure Shell server", "active": "active",
                                   "sub": "running", "enabled": "enabled", "mem": 4096000,
                                   "protect": rows["ssh.service"]["protect"]}
    assert rows["postgresql@16-main.service"]["mem"] == 900 and rows["cron.service"]["mem"] is None
    assert rows["apache2.service"]["active"] == "inactive" and rows["apache2.service"]["enabled"] == "disabled"
    assert "getty@.service" not in rows and "sshd.service" not in rows         # a template and another name


def test_a_row_carries_what_stops_along_and_the_verdict_of_each_operation():
    rows = by_unit(read(ctx_for(), scope="system"))
    nm = rows["NetworkManager.service"]["protect"]
    assert nm["stop"][0] == "refuse" and nm["disable"][0] == "refuse" and nm["restart"] == [
        "danger", "The connection drops for a few seconds."]
    assert "start" not in nm and "enable" not in nm
    assert rows["ssh.service"]["protect"]["stop"][0] == "refuse"
    # postgresql takes postgresql@16-main with it, which colleagues depend on
    assert rows["postgresql.service"]["protect"]["stop"] == ["danger", "Databases and sites stop."]
    assert "protect" not in rows["cron.service"]
    mine = by_unit(read(ctx_for("mercy"), scope="system"))
    assert "protect" not in mine["ssh.service"] and "protect" not in mine["postgresql.service"]


def test_state_and_text_filter_and_a_count_that_reads_nothing_else():
    assert [r["unit"] for r in read(ctx_for(), scope="system", state="failed")["rows"]] == ["apport-autoreport.service"]
    found = read(ctx_for(), scope="system", q="SHELL")
    assert [r["unit"] for r in found["rows"]] == ["ssh.service"] and found["failed"] == 1
    ctx = ctx_for()
    assert read(ctx, scope="system", state="failed", count=True) == {"rows": [], "failed": 1}
    assert ctx.ran == [FAILED]


def test_the_long_questions_are_not_asked_at_every_look():
    ctx = ctx_for()
    for _ in range(3):
        read(ctx, scope="system")
    assert len(ctx.commands("systemctl", "show")) == 1 and len(ctx.commands(*FILES)) == 1
    assert len(ctx.commands(*LIST)) == 3


@pytest.mark.parametrize("args", [{}, {"scope": "all"}, {"scope": "system", "state": "x"}, {"scope": "system", "q": 1}])
def test_services_refuse_bad_arguments(args):
    with pytest.raises(VpcError) as error:
        read(ctx_for(), **args)
    assert error.value.code == "bad_args"


USER = ["systemctl", "--user"]
ASKED = "Id,Names,LoadState,SuccessAction,Requires,Wants,BindsTo"


def user_ctx(pc="girni", state="loaded", names="", along=""):
    return FakeCtx(pc, runs=[
        ([*USER, "show", "-p", ASKED],
         show({"Id": "gnome-terminal-server.service", "Names": names, "LoadState": state})),
        ([*USER, "show", "-p", "Id,RequiredBy,RequisiteOf,BoundBy,ConsistsOf,PropagatesStopTo"],
         show(stops("gnome-terminal-server.service", ConsistsOf=along))),
        ([*USER, "--no-ask-password"], "")])


def test_user_services_list_over_the_users_own_systemd():
    ctx = FakeCtx(runs=[
        ([*USER, "list-units", "--type=service", "--all", "--output=json"],
         units(("pipewire.service", "active", "running", "PipeWire"))),
        ([*USER, "list-unit-files", "--type=service", "--output=json"], unit_files(("pipewire.service", "enabled"))),
        ([*USER, "show", "-p"], show(stops("pipewire.service", Restart="on-failure", ControlGroup="")))])
    data = asyncio.run(services.read(ctx, {"scope": "user"}))
    assert by_unit(data)["pipewire.service"]["enabled"] == "enabled"
    assert all(env and "DBUS_SESSION_BUS_ADDRESS" in env for env in ctx.envs)


def test_svc_user_starts_and_stops_a_service_that_is_not_protected():
    ctx = user_ctx("mercy")
    assert asyncio.run(services.user_op(ctx, {"unit": "gnome-terminal-server.service", "op": "stop"})) is None
    assert ctx.ran[-1] == [*USER, "--no-ask-password", "stop", "--", "gnome-terminal-server.service"]


@pytest.mark.parametrize("op", ["stop", "restart", "disable"])
def test_svc_user_refuses_the_terminal_server_of_a_shared_pc(op):
    ctx = user_ctx("girni")
    with pytest.raises(VpcError) as error:
        asyncio.run(services.user_op(ctx, {"unit": "gnome-terminal-server.service", "op": op}))
    # the sentence of contracts 10.2: it names no PC and no program of one
    assert error.value.code == "refused" and error.value.msg.startswith("Programs of others may run in its windows.")
    assert not ctx.commands(*USER, "--no-ask-password")


def test_svc_user_looks_at_every_name_of_the_unit_and_at_what_stops_along():
    # on his own PC the terminal server itself is free: only the other name, or what stops along, can refuse it
    other_name, takes_along = "org.gnome.Shell@wayland.service", "vpc-agent.service"
    for ctx in (user_ctx("mercy", names=other_name), user_ctx("mercy", along=takes_along)):
        with pytest.raises(VpcError) as error:
            asyncio.run(services.user_op(ctx, {"unit": "gnome-terminal-server.service", "op": "stop"}))
        assert error.value.code == "refused" and not ctx.commands(*USER, "--no-ask-password")


def test_svc_user_knows_only_the_units_that_systemd_knows():
    with pytest.raises(VpcError) as error:
        asyncio.run(services.user_op(user_ctx(state="not-found"), {"unit": "x.service", "op": "start"}))
    assert error.value.code == "not_found"
    for unit in ("*.service", "-H.service", "poweroff.target", "a b.service"):
        with pytest.raises(VpcError) as error:
            asyncio.run(services.user_op(user_ctx(), {"unit": unit, "op": "start"}))
        assert error.value.code == "bad_args"


def test_a_failing_command_says_its_last_line_masked():
    along = "Id,RequiredBy,RequisiteOf,BoundBy,ConsistsOf,PropagatesStopTo"
    ctx = FakeCtx(runs=[
        ([*USER, "show", "-p", ASKED], show({"Id": "a.service", "Names": "", "LoadState": "loaded"})),
        ([*USER, "show", "-p", along], show(stops("a.service"))),
        ([*USER, "--no-ask-password"], 1, "", "Failed to start: --password hunter2\n")])
    with pytest.raises(VpcError) as error:
        asyncio.run(services.user_op(ctx, {"unit": "a.service", "op": "start"}))
    assert error.value.code == "failed" and "hunter2" not in error.value.msg


def test_timers_say_their_next_and_last_run_and_what_they_start():
    ctx = FakeCtx(runs=[
        (["systemctl", "list-timers", "--all", "--output=json"], json.dumps([
            {"next": 1797998400000000, "last": 1797997801158744, "unit": "sysstat-collect.timer",
             "activates": "sysstat-collect.service"},
            {"next": 0, "last": 0, "unit": "fstrim.timer", "activates": "fstrim.service"}])),
        (["systemctl", "list-units", "--type=timer", "--all", "--output=json"],
         units(("sysstat-collect.timer", "active", "waiting", "x"), ("fstrim.timer", "inactive", "dead", "y"))),
        (["systemctl", "list-unit-files", "--type=timer", "--output=json"],
         unit_files(("sysstat-collect.timer", "enabled"), ("fstrim.timer", "disabled")))])
    rows = asyncio.run(services.timers(ctx, {}))["rows"]
    assert rows[0] == {"timer": "sysstat-collect.timer", "unit": "sysstat-collect.service", "active": "active",
                       "enabled": "enabled", "next": 1797998400, "last": 1797997801}
    assert rows[1]["next"] is None and rows[1]["last"] is None and rows[1]["active"] == "inactive"
