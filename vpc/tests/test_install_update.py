"""An update, the way back with --back, and the start-up check after a power cut (contracts 28.6)."""
import importlib.machinery
import importlib.util
import json
import os
from pathlib import Path

import pytest

from installfakes import PROGRAM, Bench
from vpc.install import fileops, rootpart

VPC = Path(__file__).resolve().parents[1]


def _boot():
    loader = importlib.machinery.SourceFileLoader("vpc_setup_boot", str(VPC / "systemd/vpc-setup-boot.py"))
    module = importlib.util.module_from_spec(importlib.util.spec_from_loader("vpc_setup_boot", loader))
    loader.exec_module(module)
    return module


@pytest.fixture
def bench(tmp_path, monkeypatch):
    made = Bench(tmp_path, monkeypatch)
    assert made.run("new").ok
    made.installed()
    return made


def _versions(bench) -> tuple:
    def read(path):
        found = bench.path(path)
        return found.read_text().strip("# \n") if found.is_file() else None

    return tuple(read(f"/opt/vpc{end}/bot.py") for end in ("", ".before"))


def test_two_updates_keep_one_version_before_and_back_returns_to_it(bench):
    for build, note in (("2026-12-26.1", "two"), ("2026-12-27.1", "three")):
        bench.make_release(build, note)
        assert bench.run("update", {}).ok
    assert _versions(bench) == ("three", "two") and not bench.path("/opt/vpc.older").exists()
    assert bench.run("back", {}).ok
    assert _versions(bench) == ("two", "three")
    assert json.loads(bench.path("/etc/vpc/setup.json").read_text())["build"] == "2026-12-27.1"


def test_back_returns_the_environment_of_that_version(bench):
    venv = bench.path("/home/u/.local/share/vpc/venv")
    (venv / "mark").write_text("of one")
    bench.make_release("2026-12-26.1", "two")
    assert bench.run("update", {}).ok
    (venv / "mark").write_text("of two")
    assert bench.run("back", {}).ok
    assert (venv / "mark").read_text() == "of one"


def test_back_without_a_version_before_says_so(bench, monkeypatch):
    monkeypatch.setenv("SUDO_USER", "")                 # prepare() sets it for the rest of the process
    message = {"kind": "back", "user": "u", "answers": {}, "front": None, "staging": False, "purge": False}
    with pytest.raises(rootpart.Refused, match="no version before this one"):
        rootpart.prepare(bench.ctx(), message, bench.path(PROGRAM))
    assert _versions(bench) == ("one", None)


@pytest.mark.parametrize("written", [None, "{half", "{}"], ids=["lost", "damaged", "emptied"])
def test_a_lost_list_of_peers_is_not_an_empty_one(bench, monkeypatch, written):
    """The page files are made from these facts: browsers forget the PCs that they no longer list (27.1)."""
    monkeypatch.setenv("SUDO_USER", "")
    listed = {"mine.example": {"name": "mercy", "page": "mine", "shared": False}}
    bench.facts["peers"] = listed                       # what facts.py reads from pcs.json
    if written is not None:
        bench.put("/var/lib/vpc/peers.json", written, 0o600)
    message = {"kind": "repair", "user": "u", "answers": {}, "front": None, "staging": False, "purge": False}
    facts = rootpart.prepare(bench.ctx(), message, bench.path(PROGRAM))[1]
    assert facts["peers"] == ({} if written == "{}" else listed)


def test_the_same_build_again_leaves_the_version_before_alone(bench):
    bench.make_release("2026-12-26.1", "two")
    assert bench.run("update", {}).ok
    assert bench.run("repair", {}).ok
    assert _versions(bench) == ("two", "one") and not bench.path("/opt/vpc.new").exists()


def test_a_repair_of_damaged_files_keeps_the_version_before(bench):
    bench.make_release("2026-12-26.1", "two")
    assert bench.run("update", {}).ok
    bench.path("/opt/vpc/bot.py").write_text("# broken\n")
    assert bench.run("repair", {}).ok
    assert _versions(bench) == ("two", "one") and not bench.path("/opt/vpc.older").exists()


def test_the_root_service_is_told_what_code_comes(bench):
    bench.asked.clear()
    bench.make_release("2026-12-26.1", "two")
    assert bench.run("update", {}).ok
    assert [(a["cmd"], a.get("on")) for a in bench.asked] == [("setup", True), ("setup", False)]
    assert bench.asked[0]["code"] == "h" * 64


def test_a_door_that_does_not_answer_after_an_update_goes_back(bench, monkeypatch):
    import sys
    bench.make_release("2026-12-26.1", "two")
    verify = sys.modules["vpc.install.verify"]
    looked = []

    def one(id, build=""):
        looked.append(id)
        broken = id == "page" and looked.count("page") > 1           # it worked before the update
        return {"state": "fails" if broken else "works", "why": "The door does not answer." if broken else ""}

    monkeypatch.setattr(verify, "one", one)
    result = bench.run("update", {})
    assert not result.ok and result.put_back and result.error == "The door does not answer."
    assert _versions(bench)[0] == "one"


def test_what_did_not_work_before_is_no_reason_to_go_back(bench, monkeypatch):
    import sys
    bench.make_release("2026-12-26.1", "two")
    monkeypatch.setattr(sys.modules["vpc.install.verify"], "one", lambda id, build="": {"state": "fails", "why": "down"})
    assert bench.run("update", {}).ok and _versions(bench)[0] == "two"


def _pair(tmp_path, source=".new", old=True):
    """A folder `vpc` that has changed places with `vpc<source>`, and the mark of it."""
    path = tmp_path / "opt/vpc"
    for name, text in ((path, "old"), (Path(f"{path}{source}"), "new")):
        if old or text == "new":
            name.mkdir(parents=True)
            (name / "f").write_text(text)
    pair = {"file": str(path), "from": source, "new": os.stat(f"{path}{source}").st_ino,
            "old": path.stat().st_ino if old else None}
    return path, pair


def _journal(tmp_path, pair, done=False) -> Path:
    lines = [{"t": "begin", "kind": "update", "of": 9, "facts": {}}, {"t": "before", "n": 4, "say": "", "back": []},
             {"t": "mark", "at": "exchange", "pairs": [pair]}]
    if done:
        lines.append({"t": "mark", "at": "done", "pairs": []})
    path = tmp_path / "journal"
    path.write_text("".join(json.dumps(line) + "\n" for line in lines) + '{"t": "aft')
    return path


@pytest.mark.parametrize("source, renamed", [(".new", False), (".new", True), (".before", False)])
def test_the_start_up_check_puts_a_half_done_exchange_back(tmp_path, source, renamed):
    path, pair = _pair(tmp_path, source)
    fileops.exchange(Path(f"{path}{source}"), path)
    if renamed:                                         # the old one was already moved to .before
        os.rename(f"{path}.new", f"{path}.before")
    journal = _journal(tmp_path, pair)
    boot = _boot()
    for _ in range(2):
        assert boot.main(str(journal)) == 0
        assert (path / "f").read_text() == "old" and (Path(f"{path}{source}") / "f").read_text() == "new"
    assert '{"t": "reverted", "from": 4}' in journal.read_text().splitlines()


def test_a_first_install_that_was_cut_is_moved_out_of_the_way(tmp_path):
    path, pair = _pair(tmp_path, old=False)
    os.rename(f"{path}.new", path)
    assert _boot().main(str(_journal(tmp_path, pair))) == 0
    assert not path.exists() and (Path(f"{path}.new") / "f").read_text() == "new"


def test_a_finished_exchange_is_left_alone_and_so_is_a_folder_that_is_not_ours(tmp_path):
    path, pair = _pair(tmp_path)
    fileops.exchange(Path(f"{path}.new"), path)
    assert _boot().main(str(_journal(tmp_path, pair, done=True))) == 0
    assert (path / "f").read_text() == "new"
    other = tmp_path / "etc"
    other.mkdir()
    _boot().revert({"file": str(other), "from": ".new", "new": other.stat().st_ino, "old": None})
    assert other.is_dir()
