"""The root part, its window and the package scripts when something comes in between: a second choice, a shutdown, a
run that goes on with another program, a removal or an update that did not finish (contracts 28.1, 28.2, 28.6)."""
import importlib
import json
import os
import socket
import subprocess
import sys
import tempfile
import threading
from pathlib import Path
from types import SimpleNamespace

import pytest

from installfakes import BUILD, HOME, PROGRAM, TOKEN, Bench, answers
from test_install_deb import Pc, _fill, _purge_list, package  # noqa: F401 - `package` is a fixture
from vpc.install import remote, rootpart, serve

VPC, NEXT = Path(__file__).resolve().parents[1], "2026-12-26.1"
runner =importlib.import_module("vpc.install.run")


class Killed(BaseException):
    pass


@pytest.fixture
def bench(tmp_path, monkeypatch):
    monkeypatch.setenv("SUDO_USER", "")
    return Bench(tmp_path, monkeypatch)


@pytest.fixture
def pc(package, tmp_path):  # noqa: F811
    return Pc(package[1], tmp_path)


def _message(kind: str, told: dict | None = None) -> dict:
    return {"kind": kind, "user": "u", "answers": told or {}, "front": None, "staging": False, "purge": False}


def _start(bench, kind: str, told: dict | None = None, fail=None):
    """prepare and carry_out as main() does them; `fail`: (call, error) for that step."""
    ctx = bench.ctx()
    msg = _message(kind, told)
    found, facts, given, todo = rootpart.prepare(ctx, msg, bench.path(PROGRAM))
    if kind != "resume":
        rootpart.keep_answers(ctx, msg)
    running = serve.Running(found, ctx, facts, given, todo)
    real = runner.perform

    def perform(ctx_, do, say=lambda line: None):
        if fail and do.call == fail[0]:
            raise fail[1]
        real(ctx_, do, say)

    with pytest.MonkeyPatch.context() as patch:
        patch.setattr(runner, "perform", perform)
        return rootpart.carry_out(ctx, running, todo, lambda *row: None, kind == "resume", False), ctx, todo


def _setup_json(bench) -> dict:
    return json.loads(bench.path("/etc/vpc/setup.json").read_text())


def test_what_an_earlier_run_left_for_its_way_back_is_not_used_again(bench):
    bench.ctx().note("apt_added", ["ffmpeg"])
    ctx = bench.ctx()
    rootpart.prepare(ctx, _message("new", answers()), bench.path(PROGRAM))
    assert ctx.note("apt_added") is None


@pytest.mark.parametrize("kind", ["update", "back"])
def test_go_on_is_done_with_the_version_that_the_run_began_with(bench, kind):
    assert bench.run("new").ok
    bench.installed()
    bench.make_release(NEXT, "two")
    if kind == "back":
        assert bench.run("update", {}).ok
    with pytest.raises(Killed):                                             # cut after the exchange
        _start(bench, kind, fail=("settings", Killed()))
    bench.make_release(BUILD, "one")                                        # the program that goes on is another one
    result, _, _ = _start(bench, "resume")
    assert result.ok, result.error
    wanted = NEXT if kind == "update" else BUILD
    assert _setup_json(bench)["build"] == wanted
    assert bench.path("/opt/vpc/bot.py").read_text() == ("# two\n" if kind == "update" else "# one\n")


def test_the_secrets_of_a_run_that_goes_on_are_hidden_too(bench):
    with pytest.raises(Killed):
        _start(bench, "new", answers(), ("venv", Killed()))
    ctx = bench.ctx()
    rootpart.prepare(ctx, _message("resume"), bench.path(PROGRAM))
    assert ctx.log.scrub(f"error near {TOKEN}") == "error near •••"


def test_a_removal_is_not_refused_for_files_that_differ_from_the_installed_ones(bench):
    bench.installed()
    bench.put("/opt/vpc/release.json", json.dumps({"build": BUILD, "files": {"bot.py": "0" * 64}}))
    assert rootpart.prepare(bench.ctx(), _message("remove"), bench.path(PROGRAM))[0] == "remove"


def test_an_update_that_did_not_work_is_noted_and_said_in_the_chat(bench):
    assert bench.run("new").ok
    bench.installed()
    bench.make_release(NEXT, "two")
    bench.told.clear()
    result, _, _ = _start(bench, "update", fail=("venv", runner.Failed("No wheel fits.")))
    assert not result.ok
    last = _setup_json(bench)["last"]
    assert (last["ok"], last["build"], last["say"]) == (False, NEXT, "No wheel fits.")
    assert [one[3] for one in bench.told if one[0] == "say"] == [
        f"The update of girni did not work: No wheel fits. Version {BUILD} runs again."]


def test_the_facts_name_the_choice_of_bot_back_and_the_certificates_aside(bench):
    bench.installed()
    bench.put("/etc/vpc/setup.json", json.dumps({"user": "u", "bot_back": True}))
    bench.put(f"{HOME}/docketrun-assist-acme/pc.example", "c")
    facts = rootpart.prepare(bench.ctx(), _message("update"), bench.path(PROGRAM))[1]
    assert facts["installed"]["bot_back"] is True and facts["acme"] == ["pc.example"]


def test_apt_remove_can_be_called_again_after_a_removal_that_did_not_finish(bench, monkeypatch):
    assert bench.run("new").ok
    bench.installed()
    bench.facts["registered"] = True
    gone = {"from_apt": True}
    result, _, _ = _start(bench, "remove", gone, ("unit_off", runner.Failed("systemd is busy.")))
    assert not result.ok and bench.path("/etc/vpc").exists()
    out, line = [], json.dumps(_message("remove", gone) | {"user": "u", "foreground": True})
    monkeypatch.setattr(rootpart, "context", lambda root, name: bench.ctx())
    code = []
    thread = threading.Thread(target=lambda: code.append(rootpart.main(
        SimpleNamespace(readline=lambda: line), SimpleNamespace(write=out.append, flush=lambda: None),
        bench.root, bench.path(PROGRAM))))
    thread.start()
    thread.join(60)
    assert code == [0], "".join(out)
    assert not bench.path("/etc/vpc").exists()
    assert "apt-get remove" not in (bench.fakes / "calls.log").read_text()        # apt is the one that removes


def test_a_step_that_a_shutdown_ends_puts_nothing_back(bench):
    ctx = bench.ctx()
    ctx.halt = threading.Event()
    todo = bench.plan("new", answers())
    real = runner.perform

    def perform(ctx_, do, say=lambda line: None):
        if do.call == "venv":
            ctx.halt.set()
            raise runner.Failed("pip was ended")
        real(ctx_, do, say)

    with pytest.MonkeyPatch.context() as patch:
        patch.setattr(runner, "perform", perform)
        result = bench.run("new", todo=todo, ctx=ctx)
    assert result.error == runner.SHUTDOWN and not result.put_back
    assert ctx.journal.open() and bench.path("/opt/vpc.new").is_dir()


def test_the_signal_of_a_shutdown_does_not_reach_the_programs_of_a_step():
    code = f"""
import os, signal, subprocess, sys, threading
sys.path.insert(0, {str(VPC.parent)!r})
from vpc.install import rootpart
halt = threading.Event()
rootpart.watch_shutdown(halt)
child = subprocess.Popen(["sleep", "20"])
os.kill(child.pid, signal.SIGTERM)          # systemd ends a unit by signalling every process of it
os.kill(os.getpid(), signal.SIGTERM)
print(halt.wait(5), child.poll())
child.kill()
"""
    done = subprocess.run([sys.executable, "-c", code], capture_output=True, text=True, timeout=30)
    assert done.stdout.split() == ["True", "None"], done.stderr


class _Run:
    """`subprocess`, as far as launch() uses it."""

    def __init__(self):
        self.started = 0

    def run(self, argv, **more):
        return SimpleNamespace(stdout="not-found\n", returncode=0)

    def Popen(self, argv, **more):
        self.started += 1
        return SimpleNamespace(stdin=SimpleNamespace(write=len, close=lambda: None),
                               stdout=SimpleNamespace(readline=lambda: '{"ok": true}\n'))


@pytest.mark.parametrize("case", ["finished", "running", "quiet"])
def test_a_second_choice_ends_a_finished_run_and_leaves_a_running_one(case):
    path = tempfile.mktemp(prefix="vs")
    ctx = SimpleNamespace(uid=os.getuid(), log=SimpleNamespace(scrub=lambda text: text))
    running = serve.Running("new", ctx, {}, {}, [])
    if case != "running":
        running.end_run(True, "")
    sock = socket.socket(socket.AF_UNIX)
    sock.bind(path)
    sock.listen(4)
    thread = threading.Thread(target=serve.serve, args=(running, sock), kwargs={"idle": 1.0}, daemon=True)
    thread.start()
    run = _Run()
    try:
        if case == "finished":              # its unit still serves the end page, and the name of the unit is taken
            remote.launch("change:name", "u", {}, None, False, False, run=run, sock=path)
            assert running.closed.is_set() and run.started == 1
        elif case == "running":             # however long nobody has asked
            thread.join(1.5)
            with pytest.raises(remote.Refused, match="Another setup is running"):
                remote.launch("change:name", "u", {}, None, False, False, run=run, sock=path)
            assert run.started == 0
        else:                               # nobody asks: the socket, which hands out pairing codes, does not stay
            thread.join(8)
            assert not thread.is_alive()
    finally:
        running.closed.set()
        thread.join(5)
        sock.close()
        Path(path).unlink()


def test_prerm_names_the_packages_that_stay_and_makes_no_lock_that_others_can_hold(pc):
    pc.set_up()
    (pc.top / "var/lib/vpc").mkdir(parents=True)
    (pc.top / "var/lib/vpc/packages.txt").write_text("ffmpeg installed\nlsof installed\n")
    done = pc.script("prerm", "remove")
    assert done.returncode == 0 and "ffmpeg lsof" in done.stdout, done.stdout + done.stderr
    assert (pc.top / "run/vpc-setup.lock").stat().st_mode & 0o777 == 0o600


def test_apt_purge_keeps_certificates_that_it_could_not_move(pc):
    _purge_list(pc, True)
    _fill(pc)
    (pc.top / "home/u/.local/state/vpc/certs/acme_account+key").write_text("account")
    pc._stand_in("mv", "exit 1")
    assert pc.script("postrm", "purge").returncode == 0
    assert (pc.top / "home/u/.local/state/vpc/certs/acme_account+key").read_text() == "account"
    assert not (pc.top / "var/lib/vpc").exists()
