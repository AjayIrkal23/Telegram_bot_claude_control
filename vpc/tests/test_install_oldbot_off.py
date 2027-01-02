"""Nothing starts a bot that he had switched off, and a run or a way back leaves every service as it found it
(contracts 28.6). Cut at the step, boot, and put back or remove: on a PC whose systemctl tells the truth."""
import importlib
import subprocess

import pytest
from test_install_truth import FACTS, PC, runner

from vpc.install import installed
from vpc.install.ctx import Failed

OLD_ON, OLD_OFF, OURS_OFF = "old enabled running:old", "old disabled stopped", "ours disabled stopped"
ours = importlib.import_module("vpc.install.facts_bot")


@pytest.fixture
def pc(tmp_path, monkeypatch):
    return PC(tmp_path, monkeypatch)


def _fails(pc, *says, times: int = 99):
    """These steps do not work, the first `times` times."""
    real, left = runner.perform, {say: times for say in says}

    def broken(ctx, do, told=lambda line: None):
        if left.get(do.say, 0) > 0:
            left[do.say] -= 1
            raise Failed("broken on purpose")
        real(ctx, do, told)

    pc.monkeypatch.setattr(runner, "perform", broken)


@pytest.mark.parametrize("first", [(True, True), (False, False)])
@pytest.mark.parametrize("by_hand", [True, False])
def test_a_removal_with_his_own_unit_in_place_starts_and_enables_nothing(tmp_path, monkeypatch, first, by_hand):
    pc = PC(tmp_path, monkeypatch, old=first)
    pc.dead_setup()
    pc.by_hand(by_hand)
    had = pc.unit()
    assert pc.go("remove").ok
    assert pc.unit() == had and pc.note() is None
    if not by_hand:                                             # and the next setup finds it as it is, off
        assert pc.go("new").ok and pc.go("remove").ok
        assert pc.unit() == OLD_OFF


@pytest.mark.parametrize("say", ["Setting up the bot", "Starting the bot with the PC"])
def test_a_way_back_after_a_boot_starts_the_old_program_not_ours(pc, say):
    pc.cut("new", say)
    assert pc.go("new", resume="back").put_back
    assert pc.unit() == OLD_ON


def test_a_second_try_of_a_way_back_starts_the_old_program_not_ours(pc):
    _fails(pc, "Waiting for the bot to answer", "Putting back /etc/systemd/system/claude-rc-bot.service", times=1)
    assert not pc.go("new").put_back
    assert pc.go("new", resume="back").put_back and pc.unit() == OLD_ON


@pytest.mark.parametrize("say, name, scope", [
    ("Starting the root service with the PC", "vpc-root", ""),
    ("Starting your service with your sign-in", "vpc-agent", "user-"),
    ("Starting the bot with the PC", "claude-rc-bot", ""),
])
def test_a_way_back_after_a_boot_leaves_no_new_service_running(tmp_path, monkeypatch, say, name, scope):
    pc = PC(tmp_path, monkeypatch, old=None)
    pc.cut("new", say)
    assert pc.unit(name, scope).endswith("running:ours")        # the boot started it
    assert pc.go("new", resume="back").put_back
    assert pc.unit(name, scope) == "- disabled stopped"


def _ours_off(pc):
    assert pc.go("new").ok
    pc.by_hand(False)
    assert pc.unit() == OURS_OFF


@pytest.mark.parametrize("kind", ["change:name", "repair"])
def test_a_run_that_is_put_back_leaves_our_bot_switched_off(pc, kind):
    _ours_off(pc)
    _fails(pc, "Noting the result")
    assert pc.go(kind).put_back
    assert pc.unit() == OURS_OFF


@pytest.mark.parametrize("say", ["Setting up the bot", "Noting the result"])    # a run has no step that starts it
def test_a_cut_run_leaves_our_bot_switched_off(pc, say):
    _ours_off(pc)
    pc.cut("change:name", say)
    assert pc.go("change:name", resume="back").put_back
    assert pc.unit() == OURS_OFF


@pytest.mark.parametrize("enabled, running", [(False, False), (False, True), (True, False)])
def test_bot_back_that_is_put_back_leaves_our_bot_as_it_was(pc, enabled, running):
    assert pc.go("new").ok
    for name, on in (("enabled", enabled), ("active", running)):
        if not on:
            (pc.state / name / "claude-rc-bot").unlink()
    had = pc.unit()
    _fails(pc, "Noting the change")
    assert pc.go("bot-back").put_back
    assert pc.unit() == had


def test_bot_back_whose_way_back_failed_once_does_not_leave_the_old_program_running(pc):
    assert pc.go("new").ok
    _fails(pc, "Noting the change", "Putting back /etc/systemd/system/claude-rc-bot.service", times=1)
    assert not pc.go("bot-back").put_back
    assert pc.go("bot-back", resume="back").put_back and pc.unit() == "ours enabled running:ours"


@pytest.mark.parametrize("word, running", [("activating", True), ("reloading", True), ("inactive", False),
                                           ("failed", False)])
def test_a_bot_that_systemd_is_starting_again_is_not_switched_off(pc, word, running):
    def says(argv, **more):
        if argv[:2] == ["systemctl", "is-active"] and argv[2] == "claude-rc-bot":
            return subprocess.CompletedProcess(argv, 0 if word == "active" else 3, word, "")
        return pc.says(argv, **more)

    assert FACTS.facts(pc.root, says)["old_bot_now"] == {"enabled": True, "active": running}


def _end_line(pc, **told) -> str:
    found = FACTS.facts(pc.root, pc.says)
    assert pc.go("remove", **told).ok
    return _said(found, pc, pc.rows)


def _said(found, pc, rows=()) -> str:
    return installed.removed(found, installed.bot_now(pc.root, pc.says, lambda _: None), rows)


def test_a_bot_that_did_not_run_before_the_setup_is_not_said_to_run_as_before(tmp_path, monkeypatch):
    pc = PC(tmp_path, monkeypatch, old=(True, False))           # it starts with the PC, and he had stopped it
    assert pc.go("new").ok and pc.go("bot-back").ok
    found = FACTS.facts(pc.root, pc.says)
    assert pc.go("remove").ok
    for said in (_said(found, pc, pc.rows), pc.running.progress()["done"]):
        assert said.endswith("is removed from girni. Your old bot runs.")


def test_the_end_line_says_that_his_bot_does_not_run_after_he_switched_it_off(pc):
    pc.dead_setup()
    pc.by_hand(False)
    said = _end_line(pc)
    assert "Your old bot does not run. To start it: sudo systemctl enable --now claude-rc-bot." in said
    assert "runs again" not in said


def test_the_end_line_says_that_his_bot_runs_after_he_switched_it_on(tmp_path, monkeypatch):
    pc = PC(tmp_path, monkeypatch, old=(False, False))
    pc.dead_setup()
    pc.by_hand(True)
    assert " Your old bot runs." in _end_line(pc)


def test_the_end_line_looks_at_a_bot_that_dies_after_its_start(pc):
    assert pc.go("new").ok
    (pc.state / "dies").touch()
    said = _end_line(pc)
    assert "Your old bot does not run. To start it" in said and "runs again" not in said


def test_the_end_line_of_a_test_setup_says_what_the_bot_that_was_not_touched_does(tmp_path, monkeypatch):
    pc = PC(tmp_path, monkeypatch, old=(False, False))
    assert pc.go("new", staging=True).ok
    assert "Your old bot stays off, as before." in _end_line(pc)


def test_the_end_line_names_a_running_bot_when_the_setup_no_longer_knows_of_it(pc):
    """A removal that was finished after the kept unit was gone already: the facts have no `before_unit`."""
    assert pc.go("new").ok and pc.go("remove").ok
    said = _said({"installed": {"name": "girni"}}, pc)
    assert "does not run on this PC any more" not in said and "Your old bot runs" in said
