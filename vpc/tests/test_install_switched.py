"""What he switched off stays off, whatever run comes later (contracts 28.6): our bot, the services of the app, and his
own bot while its unit was in place. On the PC of test_install_truth.py, whose systemctl tells the truth."""
import json

import pytest
from test_install_oldbot_off import OLD_OFF, OLD_ON, _fails, _said
from test_install_truth import FACTS, PC, runner

INVITE = "line:" + json.dumps({"from": {"name": "other", "host": "o.example"}, "domain": "example", "join": "j",
                               "front": {"addr": "1.2.3.4", "cert_sha256": "c" * 64}, "pc": {"host": "pc.example"}})
TOLD = {"change:join": {"invite": INVITE, "from_shared": True},
        "change:bot": {"bot": {"token": "999999:OTHER-token"}, "owner": 42}}
OFF = [(False, False), (True, False), (False, True)]       # (starts with the PC, runs); what he took away is False


@pytest.fixture
def pc(tmp_path, monkeypatch):
    return PC(tmp_path, monkeypatch)


def _set(pc, enabled: bool, running: bool, name: str = "claude-rc-bot", scope: str = ""):
    for folder, on in (("enabled", enabled), ("active", running)):
        if not on:
            (pc.state / folder / (scope + name)).unlink()


def _newer(pc):
    pc.release = pc.make_release("2026-12-26.1", "two")


@pytest.mark.parametrize("enabled, running", OFF)
@pytest.mark.parametrize("kind", ["update", "repair", "change:name", "change:join", "change:bot", "back"])
def test_a_run_leaves_our_bot_as_he_had_switched_it(pc, kind, enabled, running):
    assert pc.go("new").ok
    if kind == "back":
        _newer(pc)
        assert pc.go("update").ok
    _set(pc, enabled, running)
    had = pc.unit()
    if kind == "update":
        _newer(pc)
    assert pc.go(kind, TOLD.get(kind)).ok
    assert pc.unit() == had
    assert running == any(row["say"] == "Waiting for the bot to answer" for row in pc.rows) or kind == "change:join"


@pytest.mark.parametrize("enabled, running", OFF)
@pytest.mark.parametrize("kind", ["change:name", "update"])
def test_a_run_that_is_put_back_leaves_the_services_as_it_found_them(pc, kind, enabled, running):
    assert pc.go("new").ok
    _set(pc, enabled, running, "vpc-root")
    _set(pc, enabled, running, "vpc-agent", "user-")
    had = pc.units()
    if kind == "update":
        _newer(pc)
    _fails(pc, "Noting the result")
    assert pc.go(kind).put_back
    assert pc.units() == had


def test_a_golive_that_is_put_back_leaves_your_service_stopped(pc):
    assert pc.go("new", staging=True).ok
    _set(pc, False, False, "vpc-agent", "user-")
    _fails(pc, "Noting the result")
    assert pc.go("golive").put_back
    assert pc.unit("vpc-agent", "user-") == "ours disabled stopped"


@pytest.mark.parametrize("kind", ["update", "repair", "change:name"])
def test_a_later_run_over_his_switched_off_bot_leaves_it_off_after_a_removal(pc, kind):
    pc.dead_setup()                                 # the new bot did not live: his own unit is in place
    pc.by_hand(False)
    if kind == "update":
        _newer(pc)
    assert pc.go(kind).ok and pc.unit() == OLD_OFF          # these runs put nothing over his unit (28.6)
    found = FACTS.facts(pc.root, pc.says)
    assert pc.go("remove").ok
    assert pc.unit() == OLD_OFF
    said = _said(found, pc, pc.rows)
    # as with no run in between (test_install_oldbot_off.py): the line says what it does and how to start it
    assert "Your old bot does not run. To start it: sudo systemctl enable --now claude-rc-bot." in said


def test_a_golive_over_his_switched_off_bot_leaves_it_off_after_a_removal(pc):
    assert pc.go("new", staging=True).ok
    pc.by_hand(False)
    assert pc.go("golive").ok
    assert pc.go("remove").ok and pc.unit() == OLD_OFF


def test_a_new_bot_token_after_bot_back_and_off_leaves_his_bot_off(pc):
    assert pc.go("new").ok and pc.go("bot-back").ok
    pc.by_hand(False)
    assert pc.go("change:name").ok                  # a run that does not touch the bot must not note it as lost
    assert pc.go("change:bot", TOLD["change:bot"]).ok
    assert pc.go("remove").ok and pc.unit() == OLD_OFF


def test_a_later_run_that_is_put_back_keeps_what_the_first_setup_found(pc):
    pc.dead_setup()
    pc.by_hand(False)
    _fails(pc, "Noting the result")
    assert pc.go("repair").put_back
    assert pc.setup_json()["old_bot_was"] == {"enabled": True, "active": True} and pc.unit() == OLD_OFF


def test_a_bot_that_we_could_not_give_back_is_given_back_by_a_removal(pc):
    (pc.state / "dies").touch()                     # the old one dies at once when the setup starts it again
    pc.dead_setup()
    (pc.state / "dies").unlink()
    assert pc.note() == {"enabled": True, "active": True}
    assert pc.go("repair").ok and pc.go("remove").ok
    assert pc.unit() == OLD_ON


def _removed_but_not_started(pc):
    assert pc.go("new").ok
    real = runner.perform
    _fails(pc, "Starting your old bot")
    assert pc.go("remove").ok and pc.note() == {"enabled": True, "active": True}
    pc.monkeypatch.setattr(runner, "perform", real)  # nothing is broken from here on


def test_a_note_counts_only_while_what_was_left_is_unchanged(pc):
    _removed_but_not_started(pc)
    pc.by_hand(False)                               # he repaired it, and then he switched it off
    assert pc.go("new").ok and pc.go("remove").ok
    assert pc.unit() == OLD_OFF


def test_a_note_still_counts_while_he_has_changed_nothing(pc):
    _removed_but_not_started(pc)
    assert pc.go("new").ok and pc.go("remove").ok
    assert pc.unit() == OLD_ON


@pytest.mark.parametrize("running", [True, False])
def test_bot_back_that_is_put_back_leaves_his_own_unit_as_it_was(tmp_path, monkeypatch, running):
    pc = PC(tmp_path, monkeypatch, old=(True, running))
    pc.dead_setup()
    pc.by_hand(False)
    _fails(pc, "Noting the change")
    assert pc.go("bot-back").put_back
    assert pc.unit() == OLD_OFF


def test_after_a_boot_the_old_bot_that_was_started_by_hand_is_not_said_to_run(tmp_path, monkeypatch):
    pc = PC(tmp_path, monkeypatch, old=(False, True))
    (pc.state / "bot-token-refused").touch()
    pc.cut("new", "Waiting for the bot to answer")          # after the old one is back
    assert pc.go("new", resume="on").ok
    assert pc.unit() == OLD_OFF
    assert pc.setup_json()["last"]["say"] == "girni is set up. The new bot did not start."
