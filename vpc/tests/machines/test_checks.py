"""The checks of the rows with the old bot, without a machine: each has to turn a planted fault red. Their shell lines
run here against made-up programs of the same names, which stand first in PATH."""
import asyncio
import multiprocessing
import re
import subprocess
import sys
import time
from pathlib import Path
from types import SimpleNamespace

import pytest

from vpc.tests.machines import case, flows, oldpc, run

FAKED = {
    "systemctl": 'case "$1" in is-enabled) cat "$F/enabled";; *) cat "$F/unit-${!#}";; esac',
    "docker": 'case "$1" in ps) echo abc;; inspect) cat "$F/container";; esac',
    "runuser": 'shift 3; exec "$@"',                    # runuser -u <user> -- command
    "pm2": 'cat "$F/pm2"',
    "tmux": 'cat "$F/panes" 2>/dev/null',
    "ps": 'echo "Sat Dec 26 10:00:00 2026"',
    "pgrep": 'cat "$F/bots"',
    "readlink": 'p=${1#/proc/}; cat "$F/cwd-${p%/cwd}"',
}
PM2 = '[{"name":"vpc-test-pm2","pid":%d,"pm2_env":{"status":"%s","pm_uptime":1}}]\n'
UNIT = "MainPID=%d\nActiveState=%s\nActiveEnterTimestampMonotonic=%d\n"


class Local:
    """A machine whose programs are made up: the files of `there` say what they answer."""

    def __init__(self, folder: Path):
        self.there, self.bin = folder / "there", folder / "bin"
        self.there.mkdir()
        self.bin.mkdir()
        for name, body in FAKED.items():
            (self.bin / name).write_text(f"#!/bin/bash\n{body}\n")
            (self.bin / name).chmod(0o755)
        self.put_as("unit-vpc-test-colleague", UNIT % (11, "active", 5))
        self.put_as("unit-other-signed-in", UNIT % (12, "active", 6))
        self.put_as("container", "container /web running 2026-12-26T10:00:00Z\n")
        self.put_as("pm2", PM2 % (13, "online"))
        self.put_as("panes", "rc-demo 14 0\n")
        self.put_as("bots", "21\n")
        self.put_as("cwd-21", "/opt/vpc\n")
        self.put_as("enabled", "enabled\n")

    def put_as(self, name: str, text: str) -> None:
        (self.there / name).write_text(text)

    async def run(self, command, user="root", timeout=120):
        done = subprocess.run(["bash", "-c", command], capture_output=True, text=True, timeout=30,
                              env={"PATH": f"{self.bin}:/usr/bin:/bin", "F": str(self.there)})
        return done.returncode, done.stdout, done.stderr


class Chat:
    """A chat in which /start brings `answers` panels."""

    def __init__(self, answers: int = 1):
        self.answers, self.asked, self.message = answers, [], 0

    def say(self, text, user=1):
        self.message += 1
        for _ in range(self.answers):
            self.asked.append((time.monotonic(), "sendmessage", {"text": "benchbox"}))


def world(folder: Path, answers: int = 1) -> case.World:
    stand = SimpleNamespace(who={"pc": "benchbox", "owner": 1}, telegram=Chat(answers))
    return case.World(Local(folder), stand, None, folder)


@pytest.fixture(autouse=True)
def quick(monkeypatch):
    monkeypatch.setattr(case, "PATIENCE", 0.02)


# ---- what is none of ours

def test_a_restarted_service_of_the_colleague_is_a_change(tmp_path):
    m = Local(tmp_path)
    before = asyncio.run(oldpc.others(m))
    m.put_as("unit-vpc-test-colleague", UNIT % (99, "active", 70))      # the same state, another process
    assert asyncio.run(oldpc.others(m)) != before


@pytest.mark.parametrize("name, said", [
    ("pm2", PM2 % (0, "stopped")),
    ("container", "container /web exited 2026-12-26T10:00:00Z\n"),
    ("unit-other-signed-in", UNIT % (0, "inactive", 0)),
    ("panes", ""),
])
def test_a_program_of_the_colleague_that_stands_still_is_not_passed(tmp_path, name, said):
    m = Local(tmp_path)
    m.put_as(name, said)
    with pytest.raises(AssertionError):
        asyncio.run(oldpc.others(m))


# ---- who answers

def test_one_bot_one_answer_and_enabled_passes(tmp_path):
    asyncio.run(oldpc.alive(world(tmp_path), "/opt/vpc"))


@pytest.mark.parametrize("bots, cwd, enabled, answers", [
    ("21\n22\n", "/opt/vpc", "enabled", 1),         # a second bot process
    ("21\n", "/tmp/other", "enabled", 1),           # one, in another folder
    ("21\n", "/opt/vpc", "disabled", 1),
    ("21\n", "/opt/vpc", "enabled", 2),             # a second answer
])
def test_what_is_not_exactly_one_answering_bot_is_not_passed(tmp_path, bots, cwd, enabled, answers):
    there = world(tmp_path, answers)
    for name, text in (("bots", bots), ("cwd-21", cwd), ("cwd-22", cwd), ("enabled", enabled)):
        there.m.put_as(name, text + "\n" if not text.endswith("\n") else text)
    with pytest.raises(AssertionError):
        asyncio.run(oldpc.alive(there, "/opt/vpc"))


# ---- the PC before and after

def test_one_unit_less_is_one_difference_though_every_row_is_padded_anew():
    state = {"files": set(), "packages": set()}
    before = state | {"units": {"a.service              enabled  enabled", "a-very-long-name.service enabled  enabled"}}
    after = state | {"units": {"a.service enabled enabled"}}
    assert flows.differ(before, after) == ["- units: a-very-long-name.service enabled enabled"]


# ---- the last page after --bot-back

TODAY = """benchbox is set up.
✕ The bot answers. The new bot did not start.
✓ The root service runs.
Try 'The bot answers.' again? y/N n
"""


def test_the_page_of_today_after_the_way_back_is_not_passed():
    with pytest.raises(AssertionError):
        oldpc.says_old_bot(TODAY, "benchbox")


def test_a_page_that_names_the_old_bot_and_offers_nothing_passes():
    oldpc.says_old_bot("○ Looking\nbenchbox is set up.\n✓ Your old bot runs again.\n✓ The root service runs.\n",
                       "benchbox")


@pytest.mark.parametrize("page", [
    "benchbox is set up.\n✓ The root service runs.\n",                                  # says nothing of it
    "benchbox is set up.\n✓ Your old bot runs again.\nTry 'The app opens.' again? y/N",
    "✓ Your old bot runs again.\n",                                                     # no last page at all
])
def test_a_page_without_the_word_or_with_a_second_try_is_not_passed(page):
    with pytest.raises(AssertionError):
        oldpc.says_old_bot(page, "benchbox")


# ---- no message is lost

def test_probes_name_the_lost_and_the_one_taken_twice(tmp_path):
    from vpc.tests.machines import girni
    there = world(tmp_path, answers=0)
    told = there.s.telegram

    async def play():
        async with girni.Probes(there, every=0.01) as probes:
            await asyncio.sleep(0.05)
        for ident in range(2, told.message + 1):                    # the first one is lost
            told.asked.append((time.monotonic(), "deletemessage", {"message_id": ident}))
        told.asked.append((time.monotonic(), "deletemessage", {"message_id": 2}))
        return probes.sent, await probes.wrong()
    sent, wrong = asyncio.run(play())
    assert sent >= 3
    assert wrong == ["message 1 was taken 0 times", "message 2 was taken 2 times"]


@pytest.mark.parametrize("said, passes", [
    ("benchbox is set up.\n", True),
    ("benchbox is public already and has the bot of this program. Nothing was changed.\n", True),
    ("Another setup is running on this PC.\n", False),
])
def test_a_second_golive_may_run_or_be_refused_without_a_change(monkeypatch, said, passes):
    from vpc.tests.machines import girni

    async def typed(world, command, *rules, codes=(0,)):
        assert command == "sudo vpc setup --golive" and codes == (0, 2)
        return said
    monkeypatch.setattr(girni, "typed", typed)
    if passes:
        asyncio.run(girni.golive_again(None))
    else:
        with pytest.raises(AssertionError):
            asyncio.run(girni.golive_again(None))


# ---- the person at the terminal

TYPIST = Path(__file__).with_name("fakes") / "typist.py"


def typed(tmp_path, program: str, rules: str, limit: str = "20"):
    (tmp_path / "rules.json").write_text(rules)
    return subprocess.run([sys.executable, str(TYPIST), limit, str(tmp_path / "rules.json"), sys.executable, "-c",
                           program], capture_output=True, text=True, timeout=60)


def test_the_typist_answers_each_question_and_ends_as_the_program_does(tmp_path):
    program = ("import getpass, sys\nfirst = input('Install? y/N: ')\nsecret = getpass.getpass('Password: ')\n"
               "again = input('Install? y/N: ')\nprint('got', first, len(secret), again)\nsys.exit(7)")
    done = typed(tmp_path, program, '[["y/N: $", "y"], ["Password: $", "made-up"]]')
    assert done.returncode == 7 and "got y 7 y" in done.stdout, done.stdout + done.stderr


@pytest.mark.parametrize("asked, answer", [
    ("Install? y/N, or the number of a part to change it: ", "y"),
    ("Make it public? y/N, or the number of a part to change it: ", "y"),
    ("Go back to your old bot? y/N, or the number of a part to change it: ", "y"),
    ("Remove? y/N, or the number of a part to change it: ", "y"),
    ("  1) Wait\n  2) Make it public anyway\nChoose a number [1]: ", "2"),
    ("Try 'The bot answers.' again? y/N ", "n"),
    ("Also delete the address, PIN, paired devices, the log and the list of transfers? y/N ", None),
])
def test_the_typist_knows_what_the_setup_asks_whatever_the_run_is_called(asked, answer):
    assert next((said for pattern, said in flows.ASKS if re.search(pattern, asked)), None) == answer


def test_the_typist_gives_up_at_a_question_that_no_rule_names(tmp_path):
    done = typed(tmp_path, "input('Which one? ')", "[]", limit="2")
    assert done.returncode == 3 and "Which one?" in done.stdout


# ---- rows that run side by side

def _many(out, who):
    for number in range(40):
        run.keep(Path(out), "22.04-x11", f"{who}.{number}", {"result": "works"})


def test_two_runs_of_one_column_keep_each_others_cells(tmp_path):
    both = [multiprocessing.get_context("fork").Process(target=_many, args=(str(tmp_path), who)) for who in "ab"]
    for one in both:
        one.start()
    for one in both:
        one.join(60)
    assert len(run.results(tmp_path, "22.04-x11")) == 80
