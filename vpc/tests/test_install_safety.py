"""What must not be lost or broken on a PC that runs things already: the program while it removes itself, the old bot,
the certificates, the version before (contracts 28.6, install.md 1 and 5)."""
import importlib
import json
import os
import time
from types import SimpleNamespace

import pytest

from installfakes import BUILD, HOME, Bench, answers
from vpc.install import calls_root, calls_user, calls_vpc, fileops
from vpc.install.run import resume

runner = importlib.import_module("vpc.install.run")
UNIT, NEXT = "/etc/systemd/system/claude-rc-bot.service", "2026-12-26.1"
OLD_BOT = {"env": f"{HOME}/old-bot/.env", "folder": f"{HOME}/old-bot"}
ACME = f"{HOME}/docketrun-assist-acme"
CERTS = f"{HOME}/.local/state/vpc/certs"


class Killed(BaseException):
    pass


@pytest.fixture
def bench(tmp_path, monkeypatch):
    return Bench(tmp_path, monkeypatch)


def _old_runs(bench) -> bool:
    return "old-bot" in bench.path(UNIT).read_text() and "claude-rc-bot" in bench.system()["active"]


def test_a_removal_deletes_its_own_program_only_after_the_last_step_of_the_user(bench):
    """install.sh unpacks the setup below ~/.cache/docketrun-assist, and the user's steps run its calls_user.py."""
    bench.installed()
    todo = bench.plan("remove", {})
    at = next(n for n, do in enumerate(todo) if do.args.get("path", "").endswith("/.cache/docketrun-assist"))
    assert [do.say for do in todo[at + 1:] if not do.root] == []


def test_after_a_removal_the_old_bot_starts_with_the_pc_again(bench):
    bench.old_bot()
    assert bench.run("new").ok
    bench.installed()
    bench.facts["before_unit"] = True
    assert bench.run("remove", {}).ok
    assert _old_runs(bench) and "claude-rc-bot" in bench.system()["enabled"]        # `disable` took the link away


def test_golive_brings_the_old_bot_back_when_the_new_one_does_not_live(bench):
    bench.old_bot()
    assert bench.run("new", answers(staging=True)).ok
    bench.installed(staging=True)
    bench.facts["bot"] = OLD_BOT
    (bench.state / "bot-token-refused").touch()
    result = bench.run("golive", {})
    assert result.ok, result.error
    assert _old_runs(bench)


def test_golive_without_an_old_bot_leaves_none_running_when_it_does_not_live(bench):
    assert bench.run("new", answers(staging=True)).ok
    bench.installed(staging=True)
    (bench.state / "bot-token-refused").touch()
    assert not bench.run("golive", {}).ok
    assert "claude-rc-bot" not in bench.system()["active"] + bench.system()["enabled"]
    assert not bench.path(UNIT).exists()


def test_an_update_while_the_old_bot_runs_can_give_way_to_it_again(bench):
    bench.old_bot()
    (bench.state / "bot-token-refused").touch()
    assert bench.run("new").ok and _old_runs(bench)
    bench.installed()
    bench.facts["bot"] = OLD_BOT
    bench.make_release(NEXT, "two")
    result = bench.run("update", {})
    assert result.ok, result.error
    assert _old_runs(bench)


def test_bot_back_that_does_not_work_leaves_our_bot_running(bench, monkeypatch):
    bench.old_bot()
    assert bench.run("new").ok
    bench.installed()
    bench.facts["before_unit"] = True
    real = runner.perform

    def perform(ctx, do, say=lambda line: None):
        if do.say == "Starting your old bot":
            raise runner.Failed("The old bot did not start.")
        real(ctx, do, say)

    monkeypatch.setattr(runner, "perform", perform)
    result = bench.run("bot-back", {})
    assert not result.ok and result.put_back
    assert "/opt/vpc" in bench.path("/etc/systemd/system/claude-rc-bot.service").read_text()
    assert "claude-rc-bot" in bench.system()["active"] and "claude-rc-bot" in bench.system()["enabled"]


def test_the_old_address_loses_its_browsers_only_when_the_new_one_stays(bench):
    bench.installed()
    todo = bench.plan("change:address")
    gone = next(n for n, do in enumerate(todo) if do.call == "admin" and do.args["cmd"] == "remove_browsers")
    assert max(n for n, do in enumerate(todo) if do.call == "check" and do.args.get("fatal")) < gone


def test_an_update_keeps_the_choice_of_bot_back(bench):
    bench.installed(bot_back=True)
    bench.facts["bot"] = OLD_BOT
    for kind in ("update", "repair", "change:name"):
        assert not [do for do in bench.plan(kind, {}) if do.args.get("name", "").startswith("claude-rc-bot")], kind
    asked = bench.plan("change:bot", {"bot": {"token": "1:x"}})                     # a new bot asks for ours again
    assert [do for do in asked if do.args.get("name") == "claude-rc-bot.service"]


def test_the_look_before_an_update_takes_a_sign_of_some_seconds_ago(bench):
    """The bot writes its sign every 10 s; "it did not work before" would let a dead new bot stay."""
    alive = f"{HOME}/.local/state/claude-rc-bot/alive.json"
    bench.put(alive, json.dumps({"pid": 7, "state": "ok", "at": int(time.time()) - 14}))
    user = calls_user.User({"root": str(bench.root), "home": HOME}, sleep=lambda s: None,
                           run=lambda argv, **more: SimpleNamespace(stdout="7\n", stderr="", returncode=0))
    assert calls_user.check(user, {"id": "bot", "seconds": 5, "when": "before"})["state"] == "works"


def test_certificates_that_could_not_be_moved_aside_are_not_deleted(bench, monkeypatch):
    bench.put(f"{CERTS}/acme_account+key", "account")
    bench.put("/etc/vpc/page.json", json.dumps({"caa": True}))
    ctx = bench.ctx()
    monkeypatch.setattr(ctx, "as_user", lambda argv, check=True: None)               # mv did not work
    calls_vpc.purge(ctx, {})
    assert bench.path(f"{CERTS}/acme_account+key").read_text() == "account"


def _aside(bench) -> None:
    bench.put(f"{ACME}/acme_account+key", "account", 0o600)
    bench.put(f"{ACME}/pc.example", "certificate", 0o600)
    bench.facts["acme"] = ["acme_account+key", "pc.example"]


def test_a_new_setup_takes_back_the_certificates_of_the_same_address(bench):
    _aside(bench)
    assert bench.run("new").ok
    assert bench.path(f"{CERTS}/acme_account+key").read_text() == "account"
    assert not bench.path(ACME).exists()


def test_certificates_taken_back_are_aside_again_when_the_setup_is_put_back(bench):
    _aside(bench)
    before = bench.tree()
    (bench.state / "fail-loginctl").touch()                                          # a step after them fails
    assert not bench.run("new").ok
    assert bench.tree() == before


@pytest.mark.parametrize("told", [answers(staging=True), answers(front={"host": "other.example", "key": "k"})])
def test_certificates_stay_aside_at_a_staging_setup_and_for_another_address(bench, told):
    _aside(bench)
    assert bench.run("new", told).ok
    assert bench.path(f"{ACME}/pc.example").is_file() and not bench.path(f"{CERTS}/pc.example").exists()


@pytest.mark.parametrize("name, path, kind, now", [
    ("swap", "/opt/vpc", "update", "# one\n"),
    ("swap", "/home/u/.local/share/vpc/venv", "update", "# one\n"),
    ("swap_before", "/opt/vpc", "back", "# two\n"),
])
def test_a_kill_between_an_exchange_and_its_note_is_still_put_back(bench, monkeypatch, name, path, kind, now):
    assert bench.run("new").ok
    bench.installed()
    bench.make_release(NEXT, "two")
    if kind == "back":
        assert bench.run("update", {}).ok
    venv = bench.path("/home/u/.local/share/vpc/venv")
    had, todo, real = venv.stat().st_ino, bench.plan(kind, {}), getattr(fileops, name)

    def dies(found, *more):
        how = real(found, *more)
        if found == bench.path(path):
            raise Killed
        return how

    monkeypatch.setattr(fileops, name, dies)
    with pytest.raises(Killed):
        bench.run(kind, {}, todo=todo)
    monkeypatch.setattr(fileops, name, real)
    assert resume(bench.ctx(), todo, lambda *row: None, SimpleNamespace(is_set=lambda: False), True).put_back
    assert bench.path("/opt/vpc/bot.py").read_text() == now
    if kind == "update":
        assert venv.stat().st_ino == had


def test_a_unit_that_is_not_ours_is_not_written_over_by_the_unit_of_before(bench):
    bench.put("/var/lib/vpc-setup/before/claude-rc-bot.service", "old\n")
    bench.put(UNIT, "mine, written since\n")
    calls_root.call(bench.ctx(), "put_back", {"path": UNIT, "from": "before"})
    assert bench.path(UNIT).read_text() == "mine, written since\n"


def test_a_change_does_not_record_the_build_of_a_newer_program(bench):
    assert bench.run("new").ok
    bench.installed()
    bench.make_release(NEXT, "two")
    assert bench.run("change:name", {"name": "desk"}).ok
    found = json.loads(bench.path("/etc/vpc/setup.json").read_text())
    assert found["build"] == BUILD and found["name"] == "desk"


def test_a_failure_after_the_purge_writes_nothing_of_ours_again(bench):
    assert bench.run("new").ok
    bench.installed()
    bench.facts["registered"] = True
    (bench.state / "pkg/docketrun-assist").touch()
    (bench.state / "fail-apt-get").touch()
    assert not bench.run("remove", {"purge": True}).ok
    assert not bench.path("/var/lib/vpc-setup").exists()


def test_a_link_put_in_place_of_a_file_does_not_hand_its_target_away(bench, monkeypatch):
    """Root puts files back into the home; whoever swaps one for a link must not get its target."""
    write, path = fileops.write, bench.root / "file"
    write(path, b"x", 0o600)
    was = fileops.snapshot(path)

    def swapped(target, data, mode):
        write(target, data, mode)
        target.unlink()
        os.symlink("/etc/shadow", target)

    def chown(target, uid, gid, *, follow_symlinks=True):
        assert not (follow_symlinks and os.path.islink(target)), "the target of the link changed its owner"

    monkeypatch.setattr(fileops, "write", swapped)
    monkeypatch.setattr(os, "geteuid", lambda: 0)
    monkeypatch.setattr(os, "chown", chown)
    fileops.restore(path, was)
