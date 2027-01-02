"""What the summaries and questions say (which bot, what is asked for, which address), what a removal gives back, and
what an update that goes back announces."""
import json
import os
import stat
import sys
from pathlib import Path
from types import SimpleNamespace

import pytest
from installfakes import HOME, Bench
from test_install_bench import world  # noqa: F401 - `world` is a fixture
from test_install_oldbot_off import _fails
from test_install_setup import installed
from test_install_truth import FACTS, PC
from test_install_world import HOME as OTHER_HOME
from test_install_world import fake, server_line, write  # noqa: F401 - `fake` is a fixture

from vpc.install import plan, probes, text
from vpc.install.setup import Setup

NEXT = "2026-12-26.1"


def person(monkeypatch) -> None:
    """The user of the made-up PC, for the probes of an update and of --golive."""
    monkeypatch.setattr(probes.pwd, "getpwnam",
                        lambda name: SimpleNamespace(pw_name=name, pw_uid=os.getuid(), pw_dir=HOME))


def summary(pc, tmp_path, what: str) -> dict:
    setup = Setup(pc.release, root=pc.root, run=pc.says, look=lambda: FACTS.facts(pc.root, pc.says),
                  sock=str(tmp_path / "no.sock"))
    setup.choose(what)
    return setup.plan({})


def rows(found: dict, title: str) -> list | None:
    return next((group["rows"] for group in found["groups"] if group["title"] == title), None)


def test_golive_bot_back_update_and_remove_say_which_bot_stops_and_which_answers(tmp_path, monkeypatch):
    person(monkeypatch)
    pc = PC(tmp_path, monkeypatch)
    assert pc.go("new", staging=True).ok
    monkeypatch.setattr(probes.Probes, "running", lambda self: ["An upload of a.zip"])
    found = summary(pc, tmp_path, "golive")
    assert rows(found, "Bot") == ["Your old bot stops. The bot of this program answers afterwards."]
    assert rows(found, "PIN and login") is None and found["stops"] == ["An upload of a.zip"]
    assert rows(found, "Services") == ["1 service that starts with the PC", "claude-rc-bot"]
    assert pc.go("golive").ok

    found = summary(pc, tmp_path, "bot-back")
    assert rows(found, "Bot") == ["The bot of this program stops. Your old bot answers afterwards."]
    assert rows(found, "PIN and login") is None
    assert rows(summary(pc, tmp_path, "remove"), "Bot") == [
        "The bot of this program stops. Your old bot answers afterwards."]
    pc.release = pc.make_release(NEXT, "two")
    found = summary(pc, tmp_path, "update")
    assert rows(found, "Bot") == ["The bot of this program starts anew and answers afterwards."]
    assert rows(found, "PIN and login") is None
    assert rows(found, "Packages")[0].endswith("packages from Ubuntu and what they need, nothing is upgraded.")

    assert pc.go("bot-back").ok
    assert rows(summary(pc, tmp_path, "update"), "Bot") == ["Your old bot goes on answering."]
    assert rows(summary(pc, tmp_path, "remove"), "Bot") == ["Your old bot goes on answering."]


def test_a_removal_without_an_old_bot_says_that_none_answers(tmp_path, monkeypatch):
    person(monkeypatch)
    pc = PC(tmp_path, monkeypatch, old=None)
    assert pc.go("new").ok
    assert rows(summary(pc, tmp_path, "remove"), "Bot") == [
        "The bot of this program stops. No bot answers on this PC afterwards."]


@pytest.mark.parametrize("had", [0o755, 0o700])
def test_a_removal_gives_the_settings_folder_the_mode_it_had(tmp_path, monkeypatch, had):
    pc = PC(tmp_path, monkeypatch)
    folder = pc.path(f"{HOME}/.config/claude-rc-bot")
    folder.mkdir(parents=True)
    folder.chmod(had)
    assert pc.go("new").ok and stat.S_IMODE(folder.stat().st_mode) == 0o700
    assert pc.go("remove").ok and stat.S_IMODE(folder.stat().st_mode) == had


@pytest.mark.parametrize("running, says", [(True, "Your old bot goes on answering."),
                                           (False, "Your old bot answers afterwards.")])
def test_bot_back_over_his_own_unit_says_nothing_of_a_bot_of_this_program(tmp_path, monkeypatch, running, says):
    pc = PC(tmp_path, monkeypatch)
    pc.dead_setup()                                     # the new bot did not live: his own unit is in place
    if not running:
        pc.by_hand(False)
    assert rows(summary(pc, tmp_path, "bot-back"), "Bot") == [says]
    assert pc.go("bot-back").ok                         # and a second --bot-back
    assert rows(summary(pc, tmp_path, "bot-back"), "Bot") == ["Your old bot goes on answering."]


@pytest.mark.parametrize("kind, form, server, told", [
    ("new", None, "line:x", True), ("new", None, {"no_address": True}, False),
    ("change:address", "bot", "line:x", True), ("change:address", "app", "line:x", False),
    *((kind, "app", None, False) for kind in ("repair", "back", "update", "golive", "bot-back", "change:name",
                                              "change:server", "change:join", "change:bot", "change:shared"))])
def test_the_summary_speaks_of_pin_and_login_only_when_the_run_asks_for_them(kind, form, server, told):
    facts = {"kind": kind, "home": HOME, "installed": {"form": form, "name": "girni"} if form else None}
    found = plan.groups({"server": server} if server else {}, facts, [])
    assert (rows({"groups": found}, "PIN and login") is not None) is told


@pytest.mark.parametrize("kind, staging, word, anyway", [
    ("golive", True, "Make it public?", "Make it public anyway"),
    ("golive", False, "Switch to the new bot?", ""),            # after --bot-back the PC is public already
    ("bot-back", False, "Go back to your old bot?", ""), ("update", False, "Update?", "Update anyway"),
    ("new", False, "Install?", "")])
def test_the_terminal_asks_for_what_it_does(kind, staging, word, anyway):
    prompts, picks = [], []
    found = {"groups": [], "packages": [], "stops": ["An upload of a.zip"] if anyway else []}
    term = SimpleNamespace(say=lambda *lines: None, line=lambda prompt: prompts.append(prompt) or "n",
                           pick=lambda labels: picks.append(labels) or 1)
    setup = SimpleNamespace(kind=kind, facts={"installed": {"staging": staging}}, plan=lambda answers: found)
    assert text._shown(setup, term, []) is False
    assert prompts[-1].startswith(word), prompts
    assert picks == ([["Wait", anyway]] if anyway else [])


def test_an_update_that_goes_back_announces_what_it_puts_back(tmp_path, monkeypatch):
    bench = Bench(tmp_path, monkeypatch)
    assert bench.run("new").ok
    bench.installed()
    bench.make_release(NEXT, "two")
    monkeypatch.setattr(sys.modules["vpc.common.code_hash"], "code_hash",
                        lambda folder: (Path(folder) / "bot.py").read_text())
    pc = SimpleNamespace(monkeypatch=monkeypatch)
    _fails(pc, "Noting the result")
    ctx, calls = bench.ctx(), bench.fakes / "calls.log"
    heard = ctx.ask

    def ask(sock, message):                         # the announcement, among the calls of the PC
        if message.get("code") == "# one\n":
            calls.open("a").write("announced\n")
        return heard(sock, message)

    ctx.ask = ask
    assert bench.run("update", {}, ctx=ctx).put_back
    assert [one["code"] for one in bench.asked if one["cmd"] == "setup" and one["on"]] == ["# two\n", "# one\n"]
    lines = calls.read_text().splitlines()          # the root service starts anew only after it has heard it
    assert "systemctl restart vpc-root" in lines[lines.index("announced"):]


def test_a_root_service_that_does_not_hear_it_does_not_make_the_way_back_fail(tmp_path, monkeypatch):
    bench = Bench(tmp_path, monkeypatch)
    assert bench.run("new").ok
    bench.installed()
    bench.make_release(NEXT, "two")
    _fails(SimpleNamespace(monkeypatch=monkeypatch), "Noting the result", "Telling the root service what is back")
    result = bench.run("update", {})
    assert result.put_back and not (bench.root / "var/lib/vpc-setup/journal").exists()


def address(told: dict) -> str:
    return told["text"].split("https://")[1].split()[0].rstrip(".")


def test_the_question_names_the_address_that_the_pc_gets(world):  # noqa: F811
    setup = world.setup()
    told = setup.check("server", world.line())
    assert told["ok"] and address(told) == setup.front["host"]


def test_every_try_of_a_line_without_a_key_asks_for_the_same_one(world):  # noqa: F811
    world.front.answer = {"ok": False}
    setup = world.setup()
    named = server_line(world.front.sha256, pc={"host": "pc-girni.example.org"})
    first, second = setup.check("server", named), setup.check("server", named)
    assert not first["ok"] and first["found"]["command"] == second["found"]["command"]


def test_a_new_line_of_the_server_asks_with_the_address_that_the_pc_has(world):  # noqa: F811
    installed(world)
    write(world.root, f"{OTHER_HOME}/.config/vpc/agent.json",
          json.dumps({"host": "pc.example.org", "front": {"key": "the key of this PC"}}))
    setup = world.setup()
    setup.choose("change:server")
    told = setup.check("server", world.line())
    assert told["ok"] and address(told) == "pc.example.org" and setup.front["host"] == "pc.example.org"
    assert world.front.heard[-1]["key"] == "the key of this PC"
