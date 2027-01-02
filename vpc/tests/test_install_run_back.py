"""A way back counts as done only when every part of it worked; a second try that fails again ends the run and names
what is not back, so that the PC is never locked for good. A shutdown ends every wait of a run (contracts 28.2)."""
import importlib
import threading
from types import SimpleNamespace

import pytest
from installfakes import Bench, answers
from vpc.install import facts, fileops, serve, state, text
from vpc.install.ctx import Failed

runner = importlib.import_module("vpc.install.run")
BACK, STEP = "Putting back /etc/vpc/setup.json", "Noting that the setup runs"


@pytest.fixture
def bench(tmp_path, monkeypatch):
    return Bench(tmp_path, monkeypatch)


def _breaks(monkeypatch, *says):
    real = runner.perform

    def broken(ctx, do, say=lambda line: None):
        if do.say in says:
            raise Failed("broken on purpose")
        real(ctx, do, say)

    monkeypatch.setattr(runner, "perform", broken)
    return real


def _finish(bench, ctx=None):
    """[Finish putting back] in a new process."""
    return runner.resume(ctx or bench.ctx(), bench.plan("update", {}), lambda *row: None, threading.Event(), back=True)


def _failed_update(bench, monkeypatch):
    assert bench.run("new").ok
    bench.installed()
    before = bench.tree()
    bench.make_release("2026-12-26.1", "two")
    real = _breaks(monkeypatch, "Noting the result", BACK)
    result = bench.run("update", {})
    assert (result.ok, result.put_back) == (False, False)
    assert state.read_state(bench.root)["state"] == "broken" and bench.ctx().journal.open()
    return before, real


def test_the_second_try_puts_back_what_the_first_could_not(bench, monkeypatch):
    before, real = _failed_update(bench, monkeypatch)
    monkeypatch.setattr(runner, "perform", real)
    result = _finish(bench)
    assert result.put_back and not bench.ctx().journal.open()
    assert state.read_state(bench.root)["state"] == "back"
    assert bench.path("/etc/vpc/setup.json").read_bytes() == before["etc/vpc/setup.json"][1]


def test_a_second_try_that_fails_again_ends_the_run_and_names_the_step(bench, monkeypatch):
    _failed_update(bench, monkeypatch)
    result = _finish(bench)
    assert (result.ok, result.put_back) == (False, False)
    assert f"the step '{STEP}'" in result.error and "Putting back /etc/vpc/page.json" not in result.error
    assert not bench.ctx().journal.open() and state.read_state(bench.root)["state"] == "failed"
    assert facts.facts(bench.root)["run"] is None           # nothing is locked: a setup can start again


def test_the_packages_go_also_when_only_the_second_try_can_remove_them(bench, monkeypatch):
    """The first try goes on and removes /var/lib/vpc, so the list of the packages is gone at the second one."""
    real = _breaks(monkeypatch, "Noting the result", "Removing the packages that came")
    assert not bench.run("new").put_back and bench.system()["pkg"]
    monkeypatch.setattr(runner, "perform", real)
    assert _finish(bench).put_back and not bench.system()["pkg"]


def test_a_setup_with_only_a_bot_that_is_put_back_leaves_no_folder_of_its_own(bench, monkeypatch):
    before = bench.tree()
    _breaks(monkeypatch, "Noting the result")
    only_bot = answers(server={"no_address": True}, front=None, pin=None, login={"how": "later"})
    assert bench.run("new", only_bot).put_back
    assert bench.tree() == before


def test_a_swap_that_is_done_again_after_a_cut_still_says_that_nothing_differed(tmp_path):
    path, new = tmp_path / "opt", tmp_path / "opt.new"
    for folder in (path, new):
        folder.mkdir()
        (folder / "bot.py").write_text("# one\n")
    old = path.stat().st_ino
    assert [fileops.swap(path, old), fileops.swap(path, old)] == ["same", "same"]


def test_the_second_try_starts_the_services_again_on_the_files_that_are_back(bench, monkeypatch):
    assert bench.run("new").ok
    bench.installed()
    bench.make_release("2026-12-26.1", "two")
    real, restarted, broke = runner.perform, {}, []

    def watching(ctx, do, say=lambda line: None):
        if do.say == "Noting the result":
            raise Failed("broken on purpose")
        if do.call == "swap_back" and do.args["path"] == "/opt/vpc" and not broke:
            broke.append(True)
            raise Failed("no room for a moment")
        real(ctx, do, say)
        if do.args.get("do") == "restart":
            restarted[do.args["name"]] = bench.path("/opt/vpc/bot.py").read_text().strip()

    monkeypatch.setattr(runner, "perform", watching)
    assert not bench.run("update", {}).put_back and restarted["vpc-root"] == "# two"      # the files were not back
    restarted.clear()
    assert _finish(bench).put_back
    assert restarted == {name: "# one" for name in ("vpc-root", "vpc-agent", "claude-rc-bot")}


@pytest.mark.parametrize("works_then", [False, True])
def test_the_only_copy_of_the_old_unit_stays_while_it_cannot_be_put_back(bench, monkeypatch, works_then):
    kept = bench.path("/var/lib/vpc-setup/before/claude-rc-bot.service")
    bench.old_bot()
    real = _breaks(monkeypatch, "Noting the result", "Putting back /etc/systemd/system/claude-rc-bot.service")
    assert not bench.run("new").put_back and kept.is_file()
    if works_then:
        monkeypatch.setattr(runner, "perform", real)
    assert _finish(bench).put_back == works_then
    assert kept.is_file() != works_then                     # back in place, so the copy goes as before


def _screen(bench, kind, todo, carry) -> str:
    """What the terminal says at the end of a run that did not work."""
    running = serve.Running(kind, bench.ctx(), {}, {}, todo)
    result = carry(running.say)
    running.end_run(result.ok, result.error, result.put_back)
    said = []
    setup = SimpleNamespace(kind=kind, progress=lambda after, wait: running.progress(after), end=lambda: None)
    text._follow(setup, SimpleNamespace(say=lambda *lines: said.extend(lines), hidden=lambda _: ""))
    return said[-1]


def test_the_terminal_names_the_step_that_failed_also_when_it_cannot_be_put_back(bench, monkeypatch):
    failed, todo = "Setting up the root service", bench.plan("new")
    _breaks(monkeypatch, failed, "Putting back /etc/systemd/system/vpc-root.service")
    last = _screen(bench, "new", todo, lambda say: runner.run(todo, say, threading.Event(), bench.ctx(), "new"))
    assert last.startswith(f"It did not work: {failed}. broken on purpose.")


def test_the_terminal_names_a_step_that_is_not_back_after_the_second_try(bench, monkeypatch):
    _failed_update(bench, monkeypatch)
    last = _screen(bench, "resume", bench.plan("update", {}),
                   lambda say: runner.resume(bench.ctx(), [], say, threading.Event(), back=True))
    assert last.startswith("It did not work: Noting the result. Not put back: ")


def test_a_way_back_that_a_shutdown_ends_is_no_second_try(bench, monkeypatch):
    _failed_update(bench, monkeypatch)
    ctx = bench.ctx()
    ctx.halt = threading.Event()
    ctx.halt.set()
    assert not _finish(bench, ctx).put_back and bench.ctx().journal.open()


def test_a_shutdown_ends_the_wait_for_the_network(bench, monkeypatch):
    marks = [bench.state / "offline", bench.state / "fail-apt-cache"]
    for mark in marks:
        mark.touch()
    ctx, now, slept = bench.ctx(), [0.0], []
    ctx.halt = threading.Event()
    ctx.clock = lambda: now.__setitem__(0, now[0] + 60) or now[0]
    ctx.sleep = lambda seconds: (slept.append(seconds), ctx.halt.set())
    result = bench.run("new", ctx=ctx)
    assert result.error == runner.SHUTDOWN and len(slept) == 1
    assert ctx.journal.open() and state.read_state(bench.root)["state"] == "broken"


def test_a_shutdown_ends_the_wait_for_a_secret():
    ctx = SimpleNamespace(halt=threading.Event(), log=SimpleNamespace(hide=lambda _: None, scrub=str))
    running = serve.Running("resume", ctx, {}, {}, [])
    ended = []

    def wait():
        try:
            running.wait_secret("pin")
        except RuntimeError:
            ended.append(True)

    ctx.halt.set()
    thread = threading.Thread(target=wait, daemon=True)
    thread.start()
    thread.join(5)
    stuck = thread.is_alive()
    running.stopped.set()
    assert not stuck and ended
