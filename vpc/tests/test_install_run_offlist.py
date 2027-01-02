"""A PC that was taken off the list of its bot and is still installed comes back with a run that he starts (contracts
26.5, 27.8): a new `at` in setup.json and a start of the bot, which reads it. The update of the package brings nothing
back, and every other run leaves the date of "set up on"."""
import json

import pytest
from installfakes import Bench
from test_install_world import Programs, made_pc, write

from book import Book
from vpc.install import facts, offlist

OLD, MARK = 1_766_000_000, 4_000_000_000       # the mark is Telegram's time, which may be ahead of the clock of the PC


@pytest.fixture
def bench(tmp_path, monkeypatch):
    return Bench(tmp_path, monkeypatch)


def _set_up(bench, **facts_) -> None:
    assert bench.run("new").ok
    bench.installed(at=OLD)
    bench.facts |= facts_
    path = bench.path("/etc/vpc/setup.json")
    path.write_text(json.dumps(json.loads(path.read_text()) | {"at": OLD}))
    (bench.fakes / "calls.log").write_text("")


def _at(bench) -> int:
    return json.loads(bench.path("/etc/vpc/setup.json").read_text())["at"]


def _bot_starts(bench) -> int:
    return (bench.fakes / "calls.log").read_text().count("systemctl restart claude-rc-bot")


def test_taken_off_is_a_mark_that_is_newer_than_the_setup():
    assert not offlist.taken_off({}) and not offlist.taken_off({"off_at": MARK, "installed": None})
    assert not offlist.taken_off({"installed": {"at": OLD}})
    assert not offlist.taken_off({"off_at": OLD, "installed": {"at": OLD}})
    assert offlist.taken_off({"off_at": OLD + 1, "installed": {"at": OLD}})


def test_the_facts_read_the_mark_from_the_book_of_the_bot(tmp_path):
    root = made_pc(tmp_path / "pc")
    home = facts.facts(root, run=Programs())["home"]
    write(root, "etc/vpc/setup.json", json.dumps({"build": "2026-12-24.1", "at": OLD}))
    (root / home.lstrip("/") / ".local/state/claude-rc-bot").mkdir(parents=True)
    Book(root / home.lstrip("/") / ".local/state/claude-rc-bot/book.sqlite").note("off", str(MARK))
    found = facts.facts(root, run=Programs())
    assert found["off_at"] == MARK and offlist.taken_off(found)


@pytest.mark.parametrize("kind", ["repair", "change:name", "change:server", "change:join"])
def test_a_run_that_he_starts_brings_the_pc_back(bench, kind):
    _set_up(bench, off_at=MARK)
    told = {"invite": 'line:{"join": "j", "pc": {"host": "other.example"}}'} if kind == "change:join" else {}
    assert bench.run(kind, told).ok
    assert _at(bench) > MARK and _bot_starts(bench) >= 1        # the bot reads `at` when it starts


def test_the_update_of_the_package_brings_no_pc_back(bench):
    _set_up(bench, off_at=MARK)
    bench.make_release("2026-12-26.1", "two")
    assert bench.run("update", {}).ok
    assert _at(bench) == OLD


def test_joining_again_writes_a_new_date_and_another_change_does_not(bench):
    _set_up(bench)
    assert bench.run("change:name", {"name": "other"}).ok
    assert _at(bench) == OLD
    (bench.fakes / "calls.log").write_text("")
    told = {"invite": 'line:{"join": "j", "pc": {"host": "other.example"}}'}
    assert bench.run("change:join", told).ok
    assert _at(bench) > OLD and _bot_starts(bench) == 1
