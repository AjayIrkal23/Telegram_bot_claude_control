"""What he switched off stays off and the end of a run says so; a program that only died is not switched off
(contracts 28.6). On the PC of test_install_truth.py."""
import json
import sqlite3
from contextlib import closing
from types import SimpleNamespace

import pytest
from installfakes import HOME
from test_install_bench import Root, world  # noqa: F401 - `world` is a fixture
from test_install_oldbot_off import OLD_OFF, _fails, _said
from test_install_setup import installed as set_up
from test_install_switched import TOLD, _newer, _set
from test_install_truth import FACTS, PC, runner
from test_install_words import person, rows, summary
from test_install_world import fake  # noqa: F401 - `fake` is a fixture

from vpc.install import installed, probes, shown, unattended

UNIT = "/etc/systemd/system/claude-rc-bot.service"
RUNS = "ours enabled running:ours"
START = "To start it: sudo systemctl enable --now claude-rc-bot."
BOTH = ("The root service and your service stay switched off. To start them: sudo systemctl enable --now vpc-root && "
        "systemctl --user enable --now vpc-agent")


@pytest.fixture
def pc(tmp_path, monkeypatch):
    return PC(tmp_path, monkeypatch)


def _services_off(pc):
    _set(pc, False, False, "vpc-root")
    _set(pc, False, False, "vpc-agent", "user-")


def _said_last(pc) -> str:
    return pc.setup_json()["last"]["say"]


def _died(pc):
    (pc.state / "active/claude-rc-bot").unlink()


@pytest.mark.parametrize("kind", ["update", "change:name", "change:join", "back"])
def test_a_run_leaves_the_services_off_and_says_how_to_start_them(pc, kind):
    assert pc.go("new").ok
    if kind == "back":
        _newer(pc)
        assert pc.go("update").ok
    _services_off(pc)
    if kind == "update":
        _newer(pc)
    assert pc.go(kind, TOLD.get(kind)).ok
    assert pc.units()[1:] == ["ours disabled stopped"] * 2
    assert BOTH in _said_last(pc)
    assert [one["text"] for one in pc.running.progress()["stays"]] == [BOTH]
    assert pc.running.tests()["stays"][0]["copy"] in BOTH


def test_in_the_chat_each_command_ends_its_line(pc):
    assert pc.go("new").ok
    _services_off(pc)
    pc.by_hand(False)
    _newer(pc)
    pc.told.clear()
    assert pc.go("update").ok
    assert _said_last(pc).splitlines()[1:] == [BOTH, f"The bot of this program stays switched off. {START}"]
    assert [one[3] for one in pc.told if one[0] == "say"] == [_said_last(pc)]


def test_why_the_old_bot_is_back_does_not_run_into_a_command(pc):
    pc.dead_setup()
    _set(pc, False, False, "vpc-agent", "user-")
    (pc.state / "bot-token-refused").touch()
    assert pc.go("change:name").ok
    assert _said_last(pc).splitlines()[1:] == [
        "Your service stays switched off. To start it: systemctl --user enable --now vpc-agent",
        "The new bot did not start. Your old bot runs again."]


def test_a_repair_switches_the_services_on_again(pc):
    assert pc.go("new").ok
    _services_off(pc)
    assert pc.go("repair").ok
    assert pc.units() == [RUNS] * 3 and "switched off" not in _said_last(pc)


def test_a_service_that_only_died_is_started_by_an_update(pc):
    assert pc.go("new").ok
    _set(pc, True, False, "vpc-root")
    _newer(pc)
    assert pc.go("update").ok and pc.units()[1] == RUNS and "switched off" not in _said_last(pc)


def test_a_service_that_stays_off_is_not_counted_among_those_that_start(pc, tmp_path, monkeypatch):
    person(monkeypatch)
    assert pc.go("new").ok
    _services_off(pc)
    pc.by_hand(False)
    _newer(pc)
    found = summary(pc, tmp_path, "update")
    assert rows(found, "Services") == ["1 service that starts with the PC", "vpc-setup-boot"]


@pytest.mark.parametrize("kind", ["update", "repair", "change:name"])
def test_a_run_puts_nothing_over_his_unit_that_he_switched_off(pc, kind):
    pc.dead_setup()
    pc.by_hand(False)
    if kind == "update":
        _newer(pc)
    before = FACTS.facts(pc.root, pc.says)
    assert installed.which_bot("update", before) == "Your old bot stays off, as now."
    assert pc.go(kind).ok and pc.unit() == OLD_OFF
    assert f"Your old bot stays switched off. {START}" in _said_last(pc)


def test_a_dead_old_bot_that_ours_replaced_is_not_said_to_be_as_before(pc):
    pc.dead_setup()
    _died(pc)
    assert pc.go("change:name").ok and pc.unit() == RUNS
    found = FACTS.facts(pc.root, pc.says)
    page = " ".join(rows(installed.removal(found, False), "Bot"))
    assert "does not run afterwards" in page and "as before" not in page
    assert pc.go("remove").ok
    said = _said(found, pc, pc.rows)
    assert "does not run now. It starts again with the PC. To start it now: sudo" in said and "as before" not in said


def test_a_dead_old_bot_is_named_when_ours_does_not_live_either(pc):
    pc.dead_setup()
    _died(pc)
    (pc.state / "bot-token-refused").touch()
    assert pc.go("change:name").ok
    assert f"The new bot did not start. Your old bot does not run. {START}" in _said_last(pc)


def test_a_dead_bot_of_ours_is_left_and_named_with_the_command(pc, monkeypatch):
    person(monkeypatch)
    assert pc.go("new").ok
    _died(pc)
    _newer(pc)
    assert installed.which_bot("update", FACTS.facts(pc.root, pc.says)) == \
        "The bot of this program does not run now and is not started."
    assert pc.go("update").ok and pc.unit() == "ours enabled stopped"
    assert f"The bot of this program does not run. {START}" in _said_last(pc)
    assert probes.Probes(pc.root, pc.says).bot() == ("fails", f"The bot does not run. {START}")


def test_a_boot_in_a_run_puts_nothing_back_over_a_bot_that_does_not_start_with_the_pc(pc):
    assert pc.go("new").ok
    _set(pc, False, True)
    pc.cut("change:name", "Waiting for the bot to answer")  # the boot did not start it, and the start step is done
    assert pc.go("change:name", resume="on").ok
    assert pc.unit() == "ours disabled running:ours"        # its menu is written last, with a start of its own


def test_a_bot_that_the_boot_of_a_broken_run_started_is_not_said_to_be_off(pc):
    pc.dead_setup()
    _set(pc, True, False)                                   # he stopped it: it starts again with the PC
    pc.cut("change:join", "Noting which services run", told=TOLD["change:join"])
    assert pc.unit() == "old enabled running:old"
    assert pc.go("change:join", resume="on").ok
    assert "does not run" not in _said_last(pc) and pc.running.progress().get("stays", []) == []


def test_a_broken_bot_that_does_not_start_with_the_pc_is_still_put_back(pc):
    assert pc.go("new").ok
    _set(pc, False, True)
    (pc.state / "bot-token-refused").touch()
    _newer(pc)
    assert pc.go("update").put_back


def test_a_bot_that_a_boot_started_during_a_run_gets_the_new_version(pc):
    assert pc.go("new").ok
    _set(pc, True, False)
    _newer(pc)
    pc.cut("update", "Copying this version and checking it")
    assert pc.unit() == RUNS                                # the boot started it, from the old folder
    log = pc.fakes / "calls.log"
    log.write_text("")
    assert pc.go("update", resume="on").ok
    assert "systemctl try-restart claude-rc-bot" in log.read_text()


def test_a_failed_way_back_after_bot_back_does_not_start_the_bot_that_he_switched_off(pc):
    assert pc.go("new").ok and pc.go("bot-back").ok
    pc.by_hand(False)
    real = runner.perform
    _fails(pc, "Noting the result", f"Putting back {UNIT}")
    assert not pc.go("change:bot", TOLD["change:bot"]).put_back
    assert not pc.go("change:bot", resume="back").put_back          # the second try ends the run (28.2)
    pc.monkeypatch.setattr(runner, "perform", real)
    assert pc.setup_json()["bot_back"] is False                     # ours is in place
    assert pc.go("remove").ok and pc.unit() == OLD_OFF


def test_the_line_after_a_removal_that_was_broken_off_is_about_how_it_began(pc):
    assert pc.go("new").ok
    with closing(sqlite3.connect(pc.path(f"{HOME}/.local/state/claude-rc-bot/book.sqlite"))) as db, db:
        db.execute("CREATE TABLE note (key TEXT PRIMARY KEY, value TEXT)")
        db.execute("INSERT INTO note VALUES ('board', ?)",
                   (json.dumps([{"command": "pc_ffffffff", "description": "{}"}]),))
    pc.cut("remove", "Removing /etc/vpc")
    assert pc.go("new", resume="on").ok                             # the package goes on: /opt/vpc is gone
    assert "Your old bot stays off: it would take messages" in pc.running.progress()["done"]


def test_the_window_passes_that_line_on_as_the_root_part_made_it(world):
    class Said(Root):
        def progress(self, after=0, wait=0):
            return super().progress(after, wait) | {"done": "what the root part said"}

    set_up(world)
    world.part = Said()
    setup = world.setup()
    setup.choose("remove")
    setup.plan({})
    setup.run()
    world.part.ended = "ok"
    assert setup.progress(0, 0)["done"] == "what the root part said"


def test_a_run_from_a_file_prints_what_stays_off(capsys):
    setup = SimpleNamespace(refusal=lambda: "", choose=lambda *a: None, seen={}, answers={}, run=lambda: None,
                            remote=None, plan=lambda given: {}, end=lambda: None,
                            progress=lambda after, wait: {"rows": [], "ended": "ok", "stays": [{"text": BOTH}]})
    assert unattended.run(setup, "change:name", {}) == 0
    assert BOTH in capsys.readouterr().out.splitlines()


@pytest.mark.parametrize("session, asked", [("wayland", True), ("x11", False)])
def test_signing_out_is_asked_only_where_the_extension_is_added(session, asked):
    found = {"desktop": "gnome", "session": session, "claude": "/c", "gh": "/g"}
    left = shown.left(found, {"pin": "1"}, True, False, "update")
    assert any("Sign out" in one["text"] for one in left) is asked
