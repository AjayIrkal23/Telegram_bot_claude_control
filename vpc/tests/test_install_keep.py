"""What is his stays or comes back as it was, and a removal says what it did (contracts 28.6). On the PC of
test_install_truth.py."""
import io
import json
import os
import threading
from types import SimpleNamespace

import pytest
from installfakes import HOME
from test_install_oldbot_off import OLD_ON, OURS_OFF, _fails
from test_install_truth import FACTS, PC, runner

from vpc.install import rootpart, unattended

UNIT = "/etc/systemd/system/claude-rc-bot.service"
CUSTOM = "[Service]\nExecStart=/usr/bin/python3 /home/u/old-bot/bot.py\n[Install]\nWantedBy=multi-user.target\n"
KEPT = "/var/lib/vpc-setup/before"


@pytest.fixture
def pc(tmp_path, monkeypatch):
    return PC(tmp_path, monkeypatch)


def test_a_unit_without_a_working_folder_is_kept_and_given_back(pc):
    pc.put(UNIT, CUSTOM)
    assert pc.go("new").ok
    assert pc.go("remove").ok
    assert pc.path(UNIT).read_text() == CUSTOM and pc.unit() == OLD_ON


def test_a_setup_that_is_put_back_leaves_such_a_bot_running(pc):
    pc.put(UNIT, CUSTOM)
    _fails(pc, "Noting the result")
    assert pc.go("new").put_back
    assert pc.path(UNIT).read_text() == CUSTOM and pc.unit() == OLD_ON


@pytest.mark.parametrize("text, found", [("", False), ("[Service]\nExecStart=/opt/vpc/x\n", False), (CUSTOM, True)])
def test_a_unit_that_is_empty_or_ours_is_no_bot_of_his(pc, text, found):
    pc.put(UNIT, text)
    looked = FACTS.facts(pc.root, pc.says)
    assert bool(looked["bot"]) is found and (not found or looked["bot"]["env"] == "")


def test_a_first_setup_that_is_put_back_leaves_no_empty_folder_of_a_kept_unit(pc):
    _fails(pc, "Noting the result")
    assert pc.go("new").put_back
    assert not pc.path(KEPT).exists() and not FACTS.facts(pc.root, pc.says)["before_unit"]


def test_the_old_bot_that_comes_back_keeps_what_he_changed_in_its_unit(pc):
    pc.dead_setup()
    newer = "[Service]\nWorkingDirectory=/home/u/newer-bot\n"
    pc.put(UNIT, newer)
    (pc.state / "bot-token-refused").touch()                    # ours does not live this time either
    assert pc.go("repair").ok
    assert pc.path(UNIT).read_text() == newer and pc.unit() == OLD_ON


def test_a_removal_after_a_golive_that_could_not_be_put_back_takes_our_bot_too(pc):
    assert pc.go("new", staging=True).ok
    real = runner.perform
    _fails(pc, "Noting the result", f"Putting back {UNIT}")
    assert not pc.go("golive").put_back
    assert not pc.go("golive", resume="back").put_back          # the second try ends the run (28.2)
    pc.monkeypatch.setattr(runner, "perform", real)
    assert pc.setup_json()["staging"] and pc.unit() != OLD_ON
    assert pc.go("remove").ok
    assert pc.unit() == OLD_ON


def test_a_removal_after_staging_leaves_the_bot_that_was_never_touched(pc):
    assert pc.go("new", staging=True).ok
    pc.by_hand(False)
    assert pc.go("remove").ok and pc.unit() == "old disabled stopped"


def _apt_remove(pc) -> str:
    """As prerm starts the root part: without a window, its lines on standard output."""
    me = SimpleNamespace(pw_name="u", pw_uid=os.getuid(), pw_gid=os.getgid(), pw_dir=HOME)
    pc.monkeypatch.setattr(rootpart.pwd, "getpwnam", lambda name: me)
    msg = {"kind": "remove", "user": "u", "answers": {"from_apt": True}, "staging": False, "purge": False,
           "foreground": True}
    out, code = io.StringIO(), []
    line = io.StringIO(json.dumps(msg) + "\n")     # in a thread: in the main one the root part blocks SIGTERM
    thread = threading.Thread(target=lambda: code.append(rootpart.main(line, out, pc.root, pc.path("/opt/vpc"),
                                                                      pc.wire)), daemon=True)
    thread.start()
    thread.join(60)
    assert code == [0], out.getvalue()
    return out.getvalue()


def test_apt_remove_says_what_the_bot_does_now(pc):
    assert pc.go("new").ok
    said = _apt_remove(pc)
    assert "Docketrun Assist is removed from girni. Your old bot runs again, as before." in said


def test_apt_remove_says_how_to_start_an_old_bot_that_stays_off(pc):
    pc.dead_setup()
    pc.by_hand(False)
    assert "Your old bot does not run. To start it: sudo systemctl enable --now claude-rc-bot." in _apt_remove(pc)
    assert pc.unit() != OURS_OFF


def test_a_removal_without_a_window_prints_the_end_line(capsys):
    line = "Docketrun Assist is removed from girni. Your old bot stays off, as before."
    setup = SimpleNamespace(refusal=lambda: "", choose=lambda *a: None, seen={}, answers={}, run=lambda: None,
                            remote=None, plan=lambda given: {}, end=lambda: None,
                            progress=lambda after, wait: {"rows": [], "ended": "ok", "done": line})
    assert unattended.run(setup, "remove", {}) == 0
    assert line in capsys.readouterr().out.splitlines()
