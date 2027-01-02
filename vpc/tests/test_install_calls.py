"""The names that a step may call (contracts 30.4) and what each of them does."""
import json
import os
import subprocess

import pytest

from installfakes import TOKEN, Bench
from vpc.install import botcheck, calls, calls_root, plan
from vpc.install.ctx import Failed
from vpc.install.do import Do


def _call(bench: Bench, name: str, args: dict, ctx=None):
    return calls_root.call(ctx or bench.ctx(), name, args)


def test_every_step_of_every_run_is_one_that_calls_allows(tmp_path, monkeypatch):
    bench = Bench(tmp_path, monkeypatch)
    bench.old_bot()
    for kind in plan.KINDS:
        if kind not in ("new",):
            bench.installed()
        for do in bench.plan(kind, {} if kind != "new" else None):
            calls.check(do, "/home/u")


@pytest.mark.parametrize("do, why", [
    (Do("x", root=True, call="shell", args={}), "no call"),
    (Do("x", root=True, call="gone", args={"path": "/etc/passwd"}), "no folder of this setup"),
    (Do("x", root=True, call="gone", args={"path": "/opt/vpc/../../etc"}), "no folder of this setup"),
    (Do("x", root=True, call="gone", args={"path": "/home/u/.ssh"}), "no folder of this setup"),
    (Do("x", call="gone", args={"path": "/opt/vpc"}), "no folder of this setup"),
    (Do("x", root=True, call="gone", args={"path": "/opt/vpc", "more": 1}), "arguments"),
    (Do("x", root=True, call="unit", args={"name": "ssh.service", "text": ""}), "not a unit of ours"),
    (Do("x", root=True, run=("rm", "-rf", "/")), "only the user's steps"),
    (Do("x", root=True, write=("/etc/shadow", 0o600, "x")), "no folder of this setup"),
    (Do("x", root=True, call="gone", args={"path": "/opt/vpc"},
        back=(Do("y", root=True, call="gone", args={"path": "/etc"}),)), "no folder of this setup"),
])
def test_what_no_run_of_ours_makes_is_refused(do, why):
    with pytest.raises(calls.Refused, match=why):
        calls.check(do, "/home/u")


def test_the_users_call_runs_in_a_process_of_the_user_and_takes_its_arguments_on_stdin(tmp_path, monkeypatch):
    bench = Bench(tmp_path, monkeypatch, process=True)
    ctx = bench.ctx()
    ctx.user_call("write", {"path": "/home/u/.config/vpc/a b.txt", "mode": 0o600, "text": "secret text here"})
    made = bench.path("/home/u/.config/vpc/a b.txt")
    assert made.read_text() == "secret text here" and made.stat().st_mode & 0o777 == 0o600
    log = (bench.fakes / "calls.log").read_text()
    assert "runuser -u u -- env HOME=/home/u USER=u" in log and "secret text" not in log
    with pytest.raises(Failed, match="not there"):
        ctx.user_call("tree", {"from": "/nothing", "to": "/home/u/.config/vpc/b", "owner": "user"})


def test_apt_installs_only_what_is_missing_and_removes_only_what_it_noted(tmp_path, monkeypatch):
    bench = Bench(tmp_path, monkeypatch)
    ctx = bench.ctx()
    (bench.state / "pkg/curl").touch()
    (bench.state / "unknown/gstreamer1.0-nice").touch()
    bench.path("/var/lib/vpc").mkdir(parents=True)
    new = _call(bench, "apt", {"names": ["curl", "tmux", "gstreamer1.0-nice"], "optional": ["gstreamer1.0-nice"]}, ctx)
    assert new == ["tmux"] and bench.path("/var/lib/vpc/packages.txt").read_text() == "tmux installed\n"
    log = (bench.fakes / "calls.log").read_text()
    assert "apt-get install -y --no-upgrade -o DPkg::Lock::Timeout=600 curl" not in log
    with pytest.raises(Failed, match="does not have nothing"):
        (bench.state / "unknown/nothing").touch()
        _call(bench, "apt", {"names": ["nothing"]}, ctx)
    _call(bench, "apt_gone", {"names": ["curl", "tmux"]}, ctx)
    assert bench.system()["pkg"] == ["curl"]                        # curl was there before


def test_a_package_that_another_needs_stays(tmp_path, monkeypatch):
    bench = Bench(tmp_path, monkeypatch)
    bench.path("/var/lib/vpc").mkdir(parents=True)
    ctx = bench.ctx()
    _call(bench, "apt", {"names": ["tmux", "iw"]}, ctx)
    (bench.state / "needs/tmux").write_text("byobu")
    assert _call(bench, "apt_gone", {"names": ["tmux", "iw"]}, ctx) == ["tmux"]
    assert bench.system()["pkg"] == ["tmux"]


def test_a_unit_that_systemd_refuses_is_not_put_in_place(tmp_path, monkeypatch):
    bench = Bench(tmp_path, monkeypatch)
    (bench.state / "fail-systemd-analyze").touch()
    with pytest.raises(Failed, match="is not right"):
        _call(bench, "unit", {"name": "vpc-root.service", "text": "[Service]\n"})
    assert not bench.path("/etc/systemd/system/vpc-root.service").exists()


def test_only_a_bot_that_runs_from_opt_vpc_is_stopped_or_removed_as_ours(tmp_path, monkeypatch):
    bench = Bench(tmp_path, monkeypatch)
    bench.old_bot()
    _call(bench, "service", {"name": "claude-rc-bot", "do": "stop", "ours": True})
    _call(bench, "unit_off", {"name": "claude-rc-bot.service"})
    assert bench.system()["active"] == ["claude-rc-bot"]
    assert "old-bot" in bench.path("/etc/systemd/system/claude-rc-bot.service").read_text()


def test_the_unit_of_before_is_kept_once_and_never_when_it_is_ours(tmp_path, monkeypatch):
    bench = Bench(tmp_path, monkeypatch)
    unit, kept = "/etc/systemd/system/claude-rc-bot.service", "/var/lib/vpc-setup/before/claude-rc-bot.service"
    bench.put(unit, "WorkingDirectory=/home/u/old-bot\n")
    _call(bench, "keep", {"path": unit})
    bench.put(unit, "WorkingDirectory=/home/u/another\n")
    _call(bench, "keep", {"path": unit})
    assert "old-bot" in bench.path(kept).read_text()
    bench.path(kept).unlink()
    bench.put(unit, "WorkingDirectory=/opt/vpc\n")
    _call(bench, "keep", {"path": unit})
    assert not bench.path(kept).exists()


def test_linger_stays_while_claude_sessions_run(tmp_path, monkeypatch):
    bench = Bench(tmp_path, monkeypatch)
    _call(bench, "linger", {"on": True})
    (bench.state / "claude-sessions").touch()
    _call(bench, "linger", {"on": False})
    assert bench.system()["linger"]
    (bench.state / "claude-sessions").unlink()
    _call(bench, "linger", {"on": False})
    assert not bench.system()["linger"]


def test_the_pin_of_the_old_bot_is_taken_over_and_a_new_one_only_when_there_is_none(tmp_path, monkeypatch):
    from vpc.root.auth import pin as pins

    bench = Bench(tmp_path, monkeypatch)
    old = bench.path("/home/u/.config/claude-rc-bot/pin.json")
    bench.put("/home/u/.config/claude-rc-bot/pin.json", json.dumps(pins.make("135790")), 0o600)
    bench.path("/var/lib/vpc").mkdir(parents=True)
    _call(bench, "pin", {"pin": "482913"})
    kept = json.loads(bench.path("/var/lib/vpc/pin.json").read_text())
    assert not old.exists() and pins.whole(kept) and "482913" not in json.dumps(kept)
    _call(bench, "pin", {"pin": "482913"})
    assert json.loads(bench.path("/var/lib/vpc/pin.json").read_text()) == kept


def test_what_vpc_root_is_told(tmp_path, monkeypatch):
    bench = Bench(tmp_path, monkeypatch)
    _call(bench, "admin", {"cmd": "setup", "args": {"on": True, "code_of": "/opt/vpc.new"}})
    assert bench.asked == [{"id": 1, "op": "admin", "cmd": "setup", "on": True, "code": "h" * 64}]
    ctx = bench.ctx()
    ctx.ask = lambda sock, message: {"ok": False, "msg": f"no, {TOKEN}"}
    ctx.log.hide(TOKEN)
    with pytest.raises(Failed) as said:
        _call(bench, "admin", {"cmd": "reload", "args": {}}, ctx)
    assert TOKEN not in str(said.value)


def test_what_a_removal_keeps_and_what_apt_purge_takes(tmp_path, monkeypatch):
    bench = Bench(tmp_path, monkeypatch)
    bench.put("/home/u/.config/vpc/agent.json", json.dumps({"pc": "girni", "host": "pc.example",
                                                             "front": {"key": "k"}}))
    bench.put("/etc/vpc/page.json", '{"caa": true}')
    bench.put("/var/lib/vpc/root_key.pem", "KEY")
    _call(bench, "kept", {})
    kept = bench.path("/var/lib/vpc-setup/kept.json")
    assert kept.stat().st_mode & 0o777 == 0o600 and json.loads(kept.read_text())["root_key"] == "KEY"
    state = json.loads(bench.path("/var/lib/vpc-setup/state.json").read_text())
    assert state["kept"]["host"] == "pc.example" and "KEY" not in json.dumps(state)
    lines = json.loads(bench.path("/var/lib/vpc-setup/purge.json").read_text())
    assert lines[0] == "keep:/home/u/.local/state/vpc/certs" and "/var/lib/vpc" in lines


def test_purge_moves_the_certificates_aside_only_when_a_caa_entry_names_their_account(tmp_path, monkeypatch):
    for caa in (True, False):
        bench = Bench(tmp_path / str(caa), monkeypatch)
        bench.put("/home/u/.local/state/vpc/certs/cert", "c")
        bench.put("/etc/vpc/page.json", json.dumps({"caa": caa}))
        bench.path("/var/log/vpc").mkdir(parents=True)
        ctx = bench.ctx()
        monkeypatch.setattr(ctx, "as_user", lambda argv, check=True: os.rename(*argv[1:]))
        _call(bench, "purge", {}, ctx)
        assert bench.path("/home/u/docketrun-assist-acme/cert").is_file() is caa
        assert not bench.path("/var/log/vpc").exists() and not bench.path("/home/u/.local/state/vpc").exists()


def _sh(pids: list, active: str = "active"):
    """A `systemctl` that answers the main process ids in turn."""
    class Done:
        def __init__(self, stdout):
            self.stdout = stdout

    return lambda argv: Done(active if "is-active" in argv else f"{pids.pop(0) if len(pids) > 1 else pids[0]}\n")


def test_a_service_works_when_it_is_up_and_still_the_same_a_moment_later():
    assert botcheck.stays(_sh([7]), "vpc-root", False, 5, lambda s: None)["state"] == "works"
    assert botcheck.stays(_sh([7, 8]), "vpc-root", False, 5, lambda s: None)["state"] == "fails"
    assert botcheck.stays(_sh([7], "failed"), "vpc-root", False, 5, lambda s: None)["state"] == "fails"


@pytest.mark.parametrize("alive, reaches, pids, state, restore", [
    ({"pid": 7, "state": "ok"}, True, [7], "works", None),
    ({"pid": 7, "state": "foreign"}, True, [7], "works", None),
    ({"pid": 7, "state": "token"}, True, [7], "fails", True),
    (None, True, [7], "fails", True),                       # the setup reaches Telegram and the bot does not
    (None, False, [7], "waits", None),                      # neither does: the new one stays
    ({"pid": 6, "state": "ok"}, True, [7], "fails", True),  # the note of the process before
    ({"pid": 7, "state": "ok"}, True, [7, 9], "fails", True),
])
def test_the_new_bot_is_judged_by_its_sign_of_life(tmp_path, alive, reaches, pids, state, restore):
    now = [1000.0]
    if alive:
        (tmp_path / "alive.json").write_text(json.dumps(alive | {"at": now[0]}))
    found = botcheck.bot(_sh(pids), tmp_path / "alive.json", lambda: reaches, 60,
                         lambda s: now.__setitem__(0, now[0] + s), lambda: now[0])
    assert (found["state"], found.get("restore")) == (state, restore)
    assert now[0] <= 1061


def test_a_new_bot_with_a_refused_token_gives_way_to_the_old_one(tmp_path, monkeypatch):
    bench = Bench(tmp_path, monkeypatch)
    bench.old_bot()
    (bench.state / "bot-token-refused").touch()
    result = bench.run("new")
    assert result.ok, result.error                              # the app stays, only the bot goes back
    assert "old-bot" in bench.path("/etc/systemd/system/claude-rc-bot.service").read_text()
    assert "claude-rc-bot" in bench.system()["active"]
    assert any(row[2] == botcheck.NO_TOKEN for row in bench.rows)


def test_bot_back_puts_the_old_unit_in_place(tmp_path, monkeypatch):
    bench = Bench(tmp_path, monkeypatch)
    bench.old_bot()
    assert bench.run("new").ok
    bench.installed()
    bench.facts["before_unit"] = True
    assert bench.run("bot-back", {}).ok
    assert "old-bot" in bench.path("/etc/systemd/system/claude-rc-bot.service").read_text()
    assert bench.path("/opt/vpc/bot.py").is_file() and "vpc-root" in bench.system()["active"]
    bench.facts["before_unit"] = False
    with pytest.raises(ValueError, match="no bot of before"):
        bench.plan("bot-back", {})


def test_venv_wants_every_wheel_with_its_sum(tmp_path, monkeypatch):
    seen = []
    from vpc.install import calls_user
    done = subprocess.CompletedProcess([], 0, "", "")
    user = calls_user.User({"root": str(tmp_path), "home": "/home/u"}, run=lambda argv, **kw: seen.append(argv) or done)
    calls_user.venv(user, {"path": "/home/u/.local/share/vpc/venv.new", "requirements": "/opt/r.txt"})
    made, pip = seen
    assert made[1:3] == ["-m", "venv"] and pip[1:6] == ["install", "--require-hashes", "--only-binary", ":all:",
                                                       "--no-input"]
    assert pip[-1] == str(tmp_path / "opt/r.txt")
