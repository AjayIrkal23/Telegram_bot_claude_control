"""Carrying out and putting back (install.md 1, contracts 28.2), against the made-up PC of installfakes.py."""
import importlib
import json
import subprocess
import sys
import threading

import pytest

from installfakes import JOIN, KEY, PASSWORD, PIN, TOKEN, Bench, answers
from vpc.install import state
from vpc.install.ctx import Failed

runner = importlib.import_module("vpc.install.run")
SECRETS = (TOKEN, PIN, PASSWORD, KEY, JOIN)


def _differs(before: dict, after: dict) -> list:
    return sorted(key for key in before.keys() | after.keys() if before.get(key) != after.get(key))


def _sweep(bench: Bench, monkeypatch, kind: str, told=None) -> int:
    """Each step in turn does its work and then fails. Answers how many of them put the run back."""
    before, system = bench.tree(), bench.system()
    real, undone = runner.perform, 0
    for n in range(1, len(bench.plan(kind, told)) + 1):
        todo = bench.plan(kind, told)
        target = todo[n - 1]
        if target.soft:
            continue                            # a note, never a reason: tried below

        def broken(ctx, do, say=lambda line: None, target=target):
            real(ctx, do, say)
            if do is target:
                raise Failed("broken on purpose")

        monkeypatch.setattr(runner, "perform", broken)
        result = bench.run(kind, told, todo=todo)
        monkeypatch.setattr(runner, "perform", real)
        where = f"step {n}, {target.say}"
        assert (result.ok, result.failed, result.put_back) == (False, n, True), where
        assert _differs(before, bench.tree()) == [], where
        assert bench.system() == system, where
        assert state.read_state(bench.root)["state"] == "back", where
        assert not (state.folder(bench.root) / "journal").exists(), where
        undone += 1
    return undone


def test_a_failure_at_any_step_of_a_new_setup_leaves_the_pc_as_it_was(tmp_path, monkeypatch):
    bench = Bench(tmp_path, monkeypatch)
    bench.old_bot()
    bench.put("/home/u/.config/claude-rc-bot/pin.json", "{}", 0o600)
    assert _sweep(bench, monkeypatch, "new") > 30
    assert bench.system()["active"] == ["claude-rc-bot"]                # the bot of before still runs


def test_a_failure_at_any_step_of_an_update_leaves_the_version_that_ran(tmp_path, monkeypatch):
    bench = Bench(tmp_path, monkeypatch)
    assert bench.run("new").ok
    bench.installed()
    bench.make_release("2026-12-26.1", "two")
    assert _sweep(bench, monkeypatch, "update", {}) > 25
    assert bench.path("/opt/vpc/bot.py").read_text() == "# one\n"
    assert bench.run("update", {}).ok
    assert bench.path("/opt/vpc/bot.py").read_text() == "# two\n"
    assert bench.path("/opt/vpc.before/bot.py").read_text() == "# one\n"
    assert bench.path("/home/u/.local/share/vpc/venv.before/installed").is_file()
    assert bench.path("/opt/vpc/web/assets/app-one.js").is_file()       # an open page still finds its parts


def test_a_step_that_may_fail_is_said_and_the_run_goes_on(tmp_path, monkeypatch):
    bench = Bench(tmp_path, monkeypatch)
    real = runner.perform

    def broken(ctx, do, say=lambda line: None):
        if do.soft:
            raise Failed("Telegram does not answer.")
        real(ctx, do, say)

    monkeypatch.setattr(runner, "perform", broken)
    result = bench.run("new")
    assert result.ok and any(row[1] == "failed" for row in bench.rows)


def test_stop_puts_back_what_was_done(tmp_path, monkeypatch):
    bench = Bench(tmp_path, monkeypatch)
    before, system = bench.tree(), bench.system()
    stop = threading.Event()
    todo = bench.plan("new")
    real = runner.perform

    def stopping(ctx, do, say=lambda line: None):
        real(ctx, do, say)
        if do is todo[len(todo) // 2]:
            stop.set()

    monkeypatch.setattr(runner, "perform", stopping)
    result = bench.run("new", todo=todo, stop=stop)
    assert (result.ok, result.put_back, result.error) == (False, True, runner.STOPPED)
    assert _differs(before, bench.tree()) == [] and bench.system() == system


def test_a_shutdown_ends_after_the_step_and_keeps_the_journal(tmp_path, monkeypatch):
    bench = Bench(tmp_path, monkeypatch)
    ctx = bench.ctx()
    ctx.halt = threading.Event()
    todo = bench.plan("new")
    real = runner.perform

    def going_down(c, do, say=lambda line: None):
        real(c, do, say)
        if do is todo[9]:
            ctx.halt.set()

    monkeypatch.setattr(runner, "perform", going_down)
    result = bench.run("new", todo=todo, ctx=ctx)
    assert (result.ok, result.failed, result.put_back, result.error) == (False, 11, False, runner.SHUTDOWN)
    assert ctx.journal.open()["at"] == 10 and state.read_state(bench.root)["state"] == "broken"


@pytest.mark.parametrize("mark", ["upgrades", "needs/removal"])
def test_ubuntu_wanting_to_change_other_packages_stops_everything(tmp_path, monkeypatch, mark):
    bench = Bench(tmp_path, monkeypatch)
    if mark == "upgrades":
        (bench.state / "upgrades").touch()
    else:
        (bench.bin / "apt-get").unlink()
        (bench.bin / "apt-get").write_text('#!/bin/sh\n[ "$1" = -s ] && echo "Remv firefox [1]"\nexit 0\n')
        (bench.bin / "apt-get").chmod(0o755)
    before = bench.tree()
    result = bench.run("new")
    assert not result.ok and result.put_back and "Ubuntu would have to change other packages" in result.error
    assert _differs(before, bench.tree()) == [] and bench.system()["pkg"] == []


def test_without_network_it_waits_and_goes_on(tmp_path, monkeypatch):
    bench = Bench(tmp_path, monkeypatch)
    marks = [bench.state / "offline", bench.state / "fail-apt-cache"]     # apt-cache answers nothing without network
    for mark in marks:
        mark.touch()
    ctx = bench.ctx()
    ctx.sleep = lambda seconds: [mark.unlink(missing_ok=True) for mark in marks]
    result = bench.run("new", ctx=ctx)
    assert result.ok, result.error
    assert any("This PC has no network. Waiting until" in row[2] for row in bench.rows)
    log = (state.folder(bench.root) / "setup.log").read_text()
    assert "waits for the network, step " in log       # why the step failed, else half an hour of waiting tells nothing


@pytest.mark.parametrize("held, there", [(True, False), (False, False), (True, True)])
def test_apt_held_by_another_program_is_said_and_waited_for(tmp_path, monkeypatch, held, there):
    bench = Bench(tmp_path, monkeypatch)
    if there:
        assert bench.run("new").ok                               # every package is on the PC afterwards
    lock = bench.path("/var/lib/dpkg/lock-frontend")
    lock.parent.mkdir(parents=True, exist_ok=True)
    lock.touch()
    take = "import fcntl, sys; f = open(sys.argv[1], 'rb+'); " + ("fcntl.lockf(f, fcntl.LOCK_EX); " if held else "")
    other = subprocess.Popen([sys.executable, "-c", take + "print('here', flush=True); sys.stdin.read()", str(lock)],
                             stdin=subprocess.PIPE, stdout=subprocess.PIPE, text=True)
    try:
        assert other.stdout.readline() == "here\n"
        result = bench.run("repair", {}) if there else bench.run("new")
    finally:
        other.communicate("")
    assert result.ok, result.error
    said = "Another program is installing packages. Waiting until it is done …"         # adding-a-pc.md 6
    assert any(row[2] == said for row in bench.rows) is (held and not there)    # nothing to install, nothing to wait for


def test_no_secret_reaches_a_log_the_journal_or_a_list_of_programs(tmp_path, monkeypatch):
    bench = Bench(tmp_path, monkeypatch, process=True)           # the user's steps through runuser and a real pipe
    seen = []
    real = runner.perform

    def looking(ctx, do, say=lambda line: None):
        seen.append((state.folder(bench.root) / "journal").read_text())
        real(ctx, do, say)

    monkeypatch.setattr(runner, "perform", looking)
    result = bench.run("new")
    assert result.ok, result.error
    texts = seen + [(bench.fakes / "calls.log").read_text(), (state.folder(bench.root) / "setup.log").read_text()]
    assert "runuser -u u -- env" in texts[-2]
    for secret in SECRETS:
        assert not [text for text in texts if secret in text], secret
    assert TOKEN in bench.path("/home/u/.config/claude-rc-bot/bot.env").read_text()


def test_a_removal_takes_ours_and_leaves_the_rest(tmp_path, monkeypatch):
    bench = Bench(tmp_path, monkeypatch)
    bench.old_bot()
    bench.put("/opt/theirs/file", "x")
    (bench.state / "pkg/tmux").touch()                  # was there before: it stays
    before, system = bench.tree(), bench.system()
    assert bench.run("new").ok
    bench.installed()
    bench.put("/home/u/.config/claude-rc-bot/his-note", "x")        # his own file in our folder: both stay
    packages = ["ffmpeg", "tmux"]
    result = bench.run("remove", {"purge": True, "packages": packages})
    assert result.ok, (result.error, bench.rows[-3:])
    assert bench.path("/home/u/.config/claude-rc-bot/his-note").is_file()
    after = bench.system()
    assert after["active"] == ["claude-rc-bot"] and "tmux" in after["pkg"] and "ffmpeg" not in after["pkg"]
    old = bench.path("/etc/systemd/system/claude-rc-bot.service")
    assert "old-bot" in old.read_text()
    assert bench.path("/home/u/old-bot/.env").is_file() and bench.path("/opt/theirs/file").is_file()
    assert [key for key in _differs(before, bench.tree()) if key.startswith(("opt", "etc", "usr/local"))] == []
    assert system["extensions"] == after["extensions"]


def test_the_runs_of_a_second_time_change_nothing_more(tmp_path, monkeypatch):
    bench = Bench(tmp_path, monkeypatch)
    assert bench.run("new").ok
    bench.installed()
    tree, system = bench.tree(), bench.system()
    assert bench.run("repair", {}).ok
    changed = [key for key in _differs(tree, bench.tree()) if key != "etc/vpc/setup.json"]
    assert changed == [] and bench.system() == system, changed


def test_an_answer_of_a_change_lands_as_a_new_setup_would_write_it(tmp_path, monkeypatch):
    new = Bench(tmp_path / "a", monkeypatch)
    assert new.run("new", answers(name="mercy")).ok
    changed = Bench(tmp_path / "b", monkeypatch)
    assert changed.run("new").ok
    changed.installed()
    assert changed.run("change:name", {"name": "mercy"}).ok
    for path in ("/home/u/.config/claude-rc-bot/bot.env", "/home/u/.config/vpc/agent.json", "/etc/vpc/root.json"):
        assert changed.path(path).read_text() == new.path(path).read_text(), path


@pytest.mark.parametrize("who", ["no", "yes"])
def test_a_new_address_leaves_the_pc_as_a_new_setup_with_it_would(tmp_path, monkeypatch, who):
    server = {"domain": "new", "front": {"addr": "5.6.7.8", "cert_sha256": "d" * 64}, "join": JOIN,
              "pc": {"host": "pc.new"}}
    told = answers(server="line:" + json.dumps(server), front={"host": "pc.new", "key": KEY}, shared={"who": who})
    new = Bench(tmp_path / "a", monkeypatch)
    assert new.run("new", told).ok
    changed = Bench(tmp_path / "b", monkeypatch)
    assert changed.run("new", answers(shared={"who": who})).ok
    changed.installed()
    assert changed.run("change:address", told).ok
    # the notes about the last run, and a new salt for the same PIN
    own = {"etc/vpc/setup.json", "var/lib/vpc/pin.json"}
    assert [key for key in _differs(new.tree(), changed.tree()) if key not in own] == []
