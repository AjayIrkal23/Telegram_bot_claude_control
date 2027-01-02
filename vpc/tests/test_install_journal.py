"""The journal (contracts 28.2): [Go on] and [Put everything back] work after the process is killed at any point, and a
step done twice harms nothing."""
import importlib
import importlib.machinery
import importlib.util
import json
import threading

import pytest

from installfakes import HOME, Bench
from vpc.install import fileops
from vpc.install.do import Do
from vpc.install.journal import Journal
from vpc.install.run import resume

runner = importlib.import_module("vpc.install.run")


class Killed(BaseException):
    """Not an Exception: nothing in the run catches it, as after a kill."""


def _killed(bench: Bench, monkeypatch, kind: str, n: int, after: bool, told=None):
    """A run that ends at step n, before or after the step has done its work. Answers the plan."""
    todo = bench.plan(kind, told)
    real = runner.perform

    def dies(ctx, do, say=lambda line: None):
        if do is todo[n - 1] and not after:
            raise Killed
        real(ctx, do, say)
        if do is todo[n - 1]:
            raise Killed

    monkeypatch.setattr(runner, "perform", dies)
    with pytest.raises(Killed):
        bench.run(kind, told, todo=todo)
    monkeypatch.setattr(runner, "perform", real)
    return todo


def _go_on(bench: Bench, todo, back: bool = False):
    """As a new process does it: a context of its own, so it has only what lies on the disk."""
    return resume(bench.ctx(), todo, lambda *row: None, threading.Event(), back)


def _points(bench: Bench, kind: str, told=None) -> list:
    """Each step that does its own kind of thing once: all of them would take minutes."""
    seen, out = set(), []
    for n, do in enumerate(bench.plan(kind, told), 1):
        what = (do.call or ("write" if do.write else "run"), do.root, do.args.get("do"), do.args.get("at"))
        if what not in seen:
            seen.add(what)
            out.append(n)
    return out


@pytest.mark.parametrize("after", [False, True])
def test_go_on_ends_as_a_run_that_was_never_cut(tmp_path, monkeypatch, after):
    whole = Bench(tmp_path / "whole", monkeypatch)
    assert whole.run("new").ok
    bench = Bench(tmp_path / "cut", monkeypatch)
    for n in _points(bench, "new")[::3]:
        todo = _killed(bench, monkeypatch, "new", n, after)
        result = _go_on(bench, todo)
        assert result.ok, (n, result.error)
        got, want = bench.tree(), whole.tree()
        differs = [k for k in got.keys() | want.keys() if got.get(k) != want.get(k)]
        assert [k for k in differs if not k.endswith(("setup.json", ".spare", "pin.json", ".deb"))] == [], n
        assert bench.system() == whole.system(), n
        assert bench.run("remove", {"purge": True, "packages": sorted(bench.system()["pkg"])}).ok


@pytest.mark.parametrize("after", [False, True])
def test_put_back_after_a_kill_leaves_the_pc_as_it_was(tmp_path, monkeypatch, after):
    bench = Bench(tmp_path, monkeypatch)
    bench.old_bot()
    before, system = bench.tree(), bench.system()
    for n in _points(bench, "new"):
        todo = _killed(bench, monkeypatch, "new", n, after)
        result = _go_on(bench, todo, back=True)
        assert result.put_back, n
        assert [k for k in before.keys() | bench.tree().keys() if before.get(k) != bench.tree().get(k)] == [], n
        assert bench.system() == system, n


def test_put_back_takes_the_folders_that_the_run_had_to_make(tmp_path, monkeypatch):
    """A PC where no unit of a user and no extension ever lay has not their folders afterwards either."""
    bench = Bench(tmp_path, monkeypatch)
    made = [".config/systemd/user", ".config/systemd", ".local/share/gnome-shell/extensions"]     # deepest first
    for one in made:
        bench.path(f"{HOME}/{one}").rmdir()
    bench.facts["folders_missing"] = made
    before = bench.tree()
    todo = _killed(bench, monkeypatch, "new", len(bench.plan("new")), True)
    assert _go_on(bench, todo, back=True).put_back
    assert sorted(bench.tree().keys() - before.keys()) == []


def test_an_update_cut_in_the_exchange_is_undone_at_the_start_and_done_by_go_on(tmp_path, monkeypatch):
    bench = Bench(tmp_path, monkeypatch)
    assert bench.run("new").ok
    bench.installed()
    bench.make_release("2026-12-26.1", "two")
    todo = bench.plan("update", {})
    swaps = [n for n, do in enumerate(todo, 1) if do.call == "swap"]
    _killed(bench, monkeypatch, "update", swaps[0], True, {})            # the programs changed, the environment not
    assert bench.path("/opt/vpc/bot.py").read_text() == "# two\n"

    loader = importlib.machinery.SourceFileLoader("vpc_setup_boot", str(bench.path("/usr/local/lib/vpc-setup-boot")))
    program = importlib.util.module_from_spec(importlib.util.spec_from_loader("vpc_setup_boot", loader))
    loader.exec_module(program)
    journal = bench.path("/var/lib/vpc-setup/journal")
    for _ in range(2):                                                   # a second start changes nothing more
        assert program.main(str(journal)) == 0
        assert bench.path("/opt/vpc/bot.py").read_text() == "# one\n"
        assert bench.path("/opt/vpc.new/bot.py").read_text() == "# two\n"

    result = _go_on(bench, todo)
    assert result.ok, result.error
    assert bench.path("/opt/vpc/bot.py").read_text() == "# two\n"
    assert bench.path("/opt/vpc.before/bot.py").read_text() == "# one\n"
    assert not journal.exists()


def test_each_exchange_done_twice_is_done_once(tmp_path):
    for name, text in (("vpc", "one"), ("vpc.new", "two"), ("vpc.before", "zero")):
        (tmp_path / name).mkdir()
        (tmp_path / name / "f").write_text(text)
    path, old = tmp_path / "vpc", (tmp_path / "vpc").stat().st_ino
    read = lambda name: (tmp_path / name / "f").read_text() if (tmp_path / name).exists() else None  # noqa: E731
    assert [fileops.swap(path, old), fileops.swap(path, old)] == ["done", "done"]
    assert (read("vpc"), read("vpc.before"), read("vpc.older")) == ("two", "one", "zero")
    for _ in range(2):
        fileops.swap_back(path, "done", old)
        assert (read("vpc"), read("vpc.new"), read("vpc.before")) == ("one", "two", "zero")


def test_the_environment_follows_the_programs(tmp_path):
    for name in ("venv", "venv.new", "venv.before"):
        (tmp_path / name).mkdir()
        (tmp_path / name / "f").write_text(name)
    path, old = tmp_path / "venv", (tmp_path / "venv").stat().st_ino
    assert fileops.swap(path, old, "same") == "replaced"            # the programs stayed: so does their .before
    assert (path / "f").read_text() == "venv.new" and (tmp_path / "venv.before/f").read_text() == "venv.before"
    fileops.swap_back(path, "replaced", old)
    fileops.swap_back(path, "replaced", old)
    assert (path / "f").read_text() == "venv" and not (tmp_path / "venv.older").exists()


def test_a_line_that_the_power_cut_off_is_skipped_and_the_next_one_is_whole(tmp_path):
    journal = Journal(tmp_path / "journal")
    journal.begin("new", 3, {"a": 1})
    journal.before(1, Do("one", root=True, call="gone", args={"path": "/x"}))
    with open(journal.path, "a", encoding="utf-8") as file:
        file.write('{"t": "after", "n"')
    journal.after(1, True)
    found = journal.read()
    assert found["ok"] == {1} and found["at"] == 1
    assert journal.open() == {"kind": "new", "at": 1, "of": 3, "say": "one"}
    assert all(json.loads(line) for line in journal.path.read_text().splitlines() if line.endswith("}"))


def test_the_journal_holds_no_secret(tmp_path):
    journal = Journal(tmp_path / "journal")
    back = (Do("back", call="pin", args={"pin": "482913"}, secret=("pin",)),)
    journal.begin("new", 1)
    journal.before(1, Do("PIN", root=True, call="pin", args={"pin": "482913"}, secret=("pin",), back=back))
    assert "482913" not in journal.path.read_text()
