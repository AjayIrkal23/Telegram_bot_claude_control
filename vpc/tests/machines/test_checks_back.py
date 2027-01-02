"""What the rows with the old bot ask about the PC afterwards, without a machine: its folder and unit are as they were,
the app stays through `--bot-back`, and after `--remove` the PC is as before. Each planted fault has to turn a row red."""
import asyncio
import re
from types import SimpleNamespace

import pytest

from vpc.tests.machines import case, flows, girni, oldpc
from vpc.tests.machines.cases import setup as cases
from vpc.tests.machines.cases import setup_changes
from vpc.tests.machines.test_checks import Local

APP = [(word, unit) for unit in ("vpc-root", "vpc-agent") for word in ("is-active", "is-enabled")]
LEFT = "600 tester:tester f /home/tester/.config/claude-rc-bot/bot.env"
LAST_PAGE = "benchbox is set up.\n✓ Your old bot runs again.\n"


class Made:
    """A machine that answers by what is asked; a test plants its fault in one of the answers."""

    def __init__(self):
        self.folder, self.unit, self.files = "folder-sum\n", "unit-sum\n", set()
        self.units = {one: "active" if one[0] == "is-active" else "enabled" for one in APP}

    async def run(self, command, user="root", timeout=120):
        if command.startswith("sha256sum /etc/systemd/"):
            return 0, self.unit, ""
        if "find . -type f" in command:
            return 0, self.folder, ""
        if command.startswith("cat /etc/systemd/"):
            return 0, "WorkingDirectory=/opt/vpc\n", ""
        asked = re.findall(r"(is-active|is-enabled) ([\w-]+)", command)
        return 0, "".join(f"{self.units[one]}\n" for one in asked), ""

    async def shutdown(self):
        pass

    start = shutdown


async def nothing(*_, **__):
    return ""


@pytest.fixture
def made(monkeypatch, tmp_path) -> case.World:
    """A world in which every part that needs a machine is made up; what a row asks of it is the thing under test."""
    who = {"pc": "benchbox", "owner": 1, "token": "1:made-up", "pin": "482913"}
    stand = SimpleNamespace(who=who, line="vpc1.made-up", telegram=SimpleNamespace(asked=[]))
    there = case.World(Made(), stand, None, tmp_path)

    async def state(m):
        return {"files": set(m.files), "units": set(), "packages": set()}

    async def others(m):
        return "theirs"
    for module, name in ((oldpc, "like_this_pc"), (oldpc, "alive_old"), (flows, "opened"), (cases, "setup"),
                         (cases, "works"), (flows, "typed")):
        monkeypatch.setattr(module, name, nothing)
    monkeypatch.setattr(oldpc, "others", others)
    monkeypatch.setattr(flows, "state", state)
    monkeypatch.setattr(cases, "state", state)
    return there


# ---- the rows of one step

@pytest.mark.parametrize("plant", [
    lambda m: setattr(m, "unit", "a unit without User=\n"),
    lambda m: m.files.add(LEFT),                        # the token stays in the settings folder
    lambda m: setattr(m, "folder", "another\n"),
], ids=["unit", "settings", "folder"])
def test_the_removal_has_to_give_the_pc_back_as_it_was(made, plant):
    async def play():
        got = await cases.take_over(made)
        plant(made.m)
        await cases.old_bot_comes_back(made, got)
    with pytest.raises(AssertionError):
        asyncio.run(play())


@pytest.mark.parametrize("row, after", [
    (cases.take_over, cases.old_bot_comes_back), (cases.new_bot_fails, cases.old_bot_again),
    (cases.bot_back, cases.only_old_bot)], ids=["old_bot", "bot_fails", "bot_back"])
def test_a_pc_that_is_as_before_passes(made, monkeypatch, row, after):
    async def said(*_, **__):
        return LAST_PAGE                                # what the setup and the terminal print
    monkeypatch.setattr(flows, "typed", said)
    monkeypatch.setattr(cases, "setup", said)

    async def play():
        await after(made, await row(made))
    asyncio.run(play())


@pytest.mark.parametrize("unit", APP, ids=[" ".join(one) for one in APP])
def test_the_app_has_to_stay_through_bot_back(made, monkeypatch, unit):
    async def said(*_, **__):
        return LAST_PAGE
    monkeypatch.setattr(flows, "typed", said)

    async def play():
        got = await cases.bot_back(made)
        made.m.units[unit] = "inactive" if unit[0] == "is-active" else "disabled"
        await cases.only_old_bot(made, got)
    with pytest.raises(AssertionError, match="vpc-agent"):
        asyncio.run(play())


def test_the_shell_line_about_the_app_reads_what_systemctl_answers(tmp_path):
    """A stopped or disabled unit ends systemctl with 1: the line still has to say which."""
    m = Local(tmp_path)
    (m.bin / "systemctl").write_text('#!/bin/bash\n[ "$1" = --user ] && shift\nsaid=$(cat "$F/$1-$2")\n'
                                     'echo "$said"\ncase $said in active|enabled) ;; *) exit 1;; esac\n')
    for word, unit in APP:
        m.put_as(f"{word}-{unit}", "active\n" if word == "is-active" else "enabled\n")
    asyncio.run(oldpc.app_stays(m))
    m.put_as("is-enabled-vpc-agent", "disabled\n")
    with pytest.raises(AssertionError, match="disabled"):
        asyncio.run(oldpc.app_stays(m))


# ---- the whole way

class Quiet:
    """Probes that send nothing: whether a message is lost is another test's."""

    def __init__(self, *_):
        self.sent = 0

    async def __aenter__(self):
        return self

    async def __aexit__(self, *_):
        return None

    async def wrong(self):
        return []


def walk(made, monkeypatch, at: str, plant) -> list[str]:
    """girni's way with the fault planted by the run of `vpc setup <at>`; what the row noted."""
    async def vpc(world, words, *_, **__):
        if words == at:
            plant(world.m)
        return ""

    async def alive(world, folder):
        return folder
    for name in ("page_setup", "web_sign_in", "golive_again", "certificates", "colleague_again"):
        monkeypatch.setattr(girni, name, nothing)
    monkeypatch.setattr(setup_changes, "updated", nothing)
    monkeypatch.setattr(girni, "vpc", vpc)
    monkeypatch.setattr(girni, "Probes", Quiet)
    monkeypatch.setattr(oldpc, "alive", alive)
    return asyncio.run(girni.way(made)).wrong


@pytest.mark.parametrize("at, plant, noted", [
    ("--remove", lambda m: m.files.add("644 root:root f /etc/systemd/system/vpc-root.service"), "--remove: not as"),
    ("--bot-back", lambda m: m.units.update({("is-enabled", "vpc-agent"): "disabled"}), "--bot-back: vpc-root"),
    ("--golive", lambda m: setattr(m, "folder", "another\n"), "--golive: the folder"),
    ("--bot-back", lambda m: setattr(m, "unit", "another\n"), "--bot-back: the unit"),
], ids=["root left behind", "app off", "folder", "unit"])
def test_the_whole_way_notes_what_is_not_as_before(made, monkeypatch, at, plant, noted):
    wrong = walk(made, monkeypatch, at, plant)
    assert wrong and wrong[0].startswith(noted), wrong


def test_the_whole_way_notes_nothing_on_a_pc_that_is_as_before(made, monkeypatch):
    assert walk(made, monkeypatch, "", None) == []
