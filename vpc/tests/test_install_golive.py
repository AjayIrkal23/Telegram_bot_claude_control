"""`--golive` a second time, after `--bot-back` and broken off at each step; what a broken run says; which bot the last
page speaks of (contracts 28.6). On the PC of test_install_truth.py, with a door that keeps a certificate of the
directory that it is set to."""
import json
import os
import runpy
from pathlib import Path
from types import SimpleNamespace

import pytest
from installfakes import HOME
from test_install_truth import FACTS, PC, Cut

from vpc.install import botcheck, prepare, probes, rootpart, state, verify
from vpc.install.answering import Refused
from vpc.install.journal import Journal
from vpc.install.setup import Setup

CERTS = f"{HOME}/.local/state/vpc/certs"
ALIVE = f"{HOME}/.local/state/claude-rc-bot/alive.json"
OLD, OURS = "old enabled running:old", "ours enabled running:ours"
TEST, REAL = ({"acme_account+url": one, "pc.example": one} for one in ("test", "real"))
WAYS = "sudo vpc setup, then choose Go on or Put everything back"
SEAT = '        [ "$1" = start ] && [ -f "$s/active/$scope$unit" ] && exit 0\n'
# what the door does when it starts: without a certificate it gets one from the directory that it is set to (cert.go)
DOOR = '''        c="$r/$home/.local/state/vpc/certs"; a="$r/$home/.config/vpc/agent.json"
        if [ "$unit" = vpc-agent ] && [ -f "$a" ] && [ ! -f "$c/pc.example" ]; then
            d=real; grep -q staging "$a" && d=test
            mkdir -p "$c"; echo $d > "$c/pc.example"; echo $d > "$c/acme_account+url"
        fi
'''


class Door(PC):
    def __init__(self, folder, monkeypatch):
        super().__init__(folder, monkeypatch)
        script = self.fakes / "fake"
        script.write_text(script.read_text().replace(SEAT, SEAT + DOOR))
        assert self.go("new", staging=True).ok and self.certs() == TEST

    def certs(self) -> dict:
        return {one.name: one.read_text().strip() for one in sorted(self.path(CERTS).glob("*"))}

    def directory(self) -> str:
        found = json.loads(self.path(f"{HOME}/.config/vpc/agent.json").read_text())["acme"]["directory"]
        return "test" if "staging" in found else "real"


@pytest.fixture
def pc(tmp_path, monkeypatch):
    return Door(tmp_path, monkeypatch)


def broken_at(pc, n: int, marked: bool) -> bool:
    """The power goes at step n of --golive (marked: just after it is noted as done), and the PC boots. False: there is
    no step n."""
    real = Journal.after

    def after(journal, number, ok):
        if number == n and not marked:
            raise Cut
        real(journal, number, ok)
        if number == n:
            raise Cut

    pc.monkeypatch.setattr(Journal, "after", after)
    try:
        assert pc.go("golive").ok
    except Cut:
        pc.boot()
        return True
    finally:
        pc.monkeypatch.setattr(Journal, "after", real)
    return False


def test_a_second_golive_changes_nothing(pc):
    assert pc.go("golive").ok and pc.certs() == REAL and pc.unit() == OURS
    pc.put(f"{CERTS}/acme_account+url", "the account that the CAA entry names")
    before = pc.tree()
    with pytest.raises(ValueError, match="public already and has the bot of this program. Nothing was changed."):
        pc.go("golive")
    assert pc.tree() == before


def test_golive_after_bot_back_only_brings_our_bot_back(pc):
    assert pc.go("golive").ok and pc.go("bot-back").ok and pc.unit() == OLD
    pc.put(f"{CERTS}/acme_account+url", "the account that the CAA entry names")
    assert pc.go("golive").ok
    assert pc.certs()["acme_account+url"] == "the account that the CAA entry names"
    assert pc.unit() == OURS and not pc.setup_json()["bot_back"] and not pc.setup_json()["staging"]
    assert not {"Stopping your service", "Removing the test certificates"} & {row["say"] for row in pc.rows}


@pytest.mark.parametrize("marked", [False, True])
@pytest.mark.parametrize("way", ["on", "back"])
def test_golive_broken_off_at_each_step(tmp_path, monkeypatch, way, marked):
    n = 0
    while True:
        n += 1
        pc = Door(tmp_path / str(n), monkeypatch)
        if not broken_at(pc, n, marked):
            break
        at = f"cut at step {n}, {pc.rows[n - 1]['say']}"
        result = pc.go("golive", resume=way)
        now = (pc.certs(), pc.directory(), pc.setup_json()["staging"], pc.unit())
        if way == "on":
            assert result.ok and now == (REAL, "real", False, OURS), (at, result, now)
        else:
            assert result.put_back and now == (TEST, "test", True, OLD), (at, result, now)
        assert FACTS.facts(pc.root, pc.says)["run"] is None, at
    assert n > 15


def test_a_cut_right_after_the_last_step_leaves_no_broken_run(pc, monkeypatch):
    real = Journal.done

    def done(journal):
        real(journal)
        raise Cut

    monkeypatch.setattr(Journal, "done", done)
    with pytest.raises(Cut):
        pc.go("golive")
    pc.boot()
    assert state.read_state(pc.root)["state"] == "running"      # nothing is left to go on with
    assert FACTS.facts(pc.root, pc.says)["run"] is None


@pytest.mark.parametrize("what", ["golive", "bot-back", "remove"])
def test_a_broken_run_is_refused_with_the_command_and_the_two_ways_on(pc, tmp_path, what):
    assert broken_at(pc, 8, False)
    setup = Setup(pc.release, root=pc.root, run=pc.says, look=lambda: FACTS.facts(pc.root, pc.says),
                  sock=str(tmp_path / "no.sock"))
    with pytest.raises(Refused, match=WAYS):
        setup.choose(what)
    with pytest.raises(prepare.Refused, match=WAYS):
        pc.go(what)


def test_the_sentence_of_a_broken_run_names_the_buttons_that_are_offered():
    assert state.broken({"kind": "remove", "direction": "on"}).endswith("sudo vpc setup, then choose Finish removing.")
    assert state.broken({"kind": "golive", "direction": "back"}).endswith("then choose Finish putting back.")


def test_the_start_of_the_pc_has_a_broken_run_told_once_in_the_chat(pc, monkeypatch):
    assert broken_at(pc, 8, False)
    boot = runpy.run_path(str(Path(__file__).resolve().parents[1] / "systemd/vpc-setup-boot.py"), run_name="boot")
    started = []
    boot["main"](str(state.folder(pc.root) / "journal"), start=lambda argv, **_: started.append(argv))
    (argv,) = started
    assert argv[0] == "/usr/bin/systemd-run" and argv[-2:] == ("/opt/vpc/install/rootpart.py", "--broken")
    assert "After=network-online.target" in argv
    monkeypatch.setattr(rootpart, "context", lambda root, user: pc.ctx())
    pc.told.clear()
    assert rootpart.tell_broken(pc.root) == 0 and rootpart.tell_broken(pc.root) == 0
    (said,) = [one for one in pc.told if one[0] == "say"]
    assert said[2] == 42 and said[3].startswith("girni: ") and WAYS in said[3]


def test_a_run_that_was_finished_while_the_chat_could_not_be_reached_is_not_told(pc, monkeypatch):
    assert broken_at(pc, 8, False)
    monkeypatch.setattr(rootpart, "context", lambda root, user: pc.ctx())
    tried, finished = [], []

    def unreachable(ctx, args):
        tried.append(args["text"])
        raise OSError("Network is unreachable")

    monkeypatch.setattr(rootpart, "tell", unreachable)
    finish = lambda seconds: finished or finished.append(pc.go("golive", resume="on").ok)  # noqa: E731
    assert rootpart.tell_broken(pc.root, wait=finish) == 0 and finished == [True] and len(tried) == 1


def test_each_try_says_what_holds_then(pc, monkeypatch):
    assert broken_at(pc, 8, False)
    monkeypatch.setattr(rootpart, "context", lambda root, user: pc.ctx())
    said = []

    def late(ctx, args):
        said.append(args["text"])
        if len(said) == 1:
            raise OSError("Network is unreachable")

    monkeypatch.setattr(rootpart, "tell", late)
    begun_to_go_back = lambda seconds: state.write_state(pc.root, direction="back")  # noqa: E731
    assert rootpart.tell_broken(pc.root, wait=begun_to_go_back) == 0
    assert WAYS in said[0] and said[1].endswith("then choose Finish putting back.")


def test_without_a_broken_run_the_chat_hears_nothing_and_no_journal_appears(pc):
    pc.told.clear()
    assert rootpart.tell_broken(pc.root) == 0
    assert not pc.told and not (state.folder(pc.root) / "journal").exists()


def test_the_bot_line_says_which_bot_answers(pc, monkeypatch):
    monkeypatch.setattr(probes.pwd, "getpwnam",
                        lambda name: SimpleNamespace(pw_name=name, pw_uid=os.getuid(), pw_dir=HOME))
    monkeypatch.setattr(probes, "telegram", SimpleNamespace(me=lambda token: {}, Refused=OSError))  # no call leaves
    monkeypatch.setattr(verify, "make", lambda: probes.Probes(pc.root, pc.says))
    verify.ROWS.clear()
    verify._about.clear()
    works = {"id": "bot", "say": "Your old bot answers.", "state": "works"}
    assert verify._ids(verify.make(), {}, {})[0] == "bot" and verify.one("bot") == works       # --staging
    assert pc.go("golive").ok and pc.go("bot-back").ok
    pc.path(ALIVE).unlink()                                                 # the old program writes no sign of life
    ids = verify._ids(verify.make(), {}, {})
    assert "bot" in ids and "list" not in ids and verify.one("bot") == works
    (pc.state / "active/claude-rc-bot").unlink()
    found = verify.one("bot")
    assert (found["state"], found["say"]) == ("fails", "Your old bot does not run.")
    assert "sudo systemctl status claude-rc-bot" in found["why"]


def test_stays_up_counts_from_its_own_start_not_the_restarts_of_before():
    """girni: `NRestarts=254` from days before; only the process that runs now and its next moments count."""
    def stays(pids: list) -> str:
        def sh(argv):
            said = "254" if "NRestarts" in argv else pids.pop(0) if "show" in argv else "active"
            return SimpleNamespace(stdout=f"{said}\n")
        return botcheck.stays(sh, "claude-rc-bot", False, 10, sleep=lambda seconds: None)["state"]

    assert stays(["901", "901"]) == "works"
    assert stays(["901", "902"]) == "fails"                     # it was started again meanwhile
