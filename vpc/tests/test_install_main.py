"""The program that he starts: its arguments, the file of answers, when it opens a page and when it asks in the
terminal, and the two ways without a question."""
import json
import sys
from types import SimpleNamespace

import pytest
from test_install_bench import PIN, world  # noqa: F401 - `world` is a fixture
from test_install_setup import installed
from test_install_world import JOIN, TOKEN, fake, server_line, write  # noqa: F401 - `fake` is a fixture

from vpc.install import main, second, text, web
from vpc.install.answering import Refused
from vpc.install.terminal import Terminal


def start(world, *argv, env: dict | None = None) -> int:
    make = lambda release, staging: world.setup(staging=staging)  # noqa: E731
    return main.main(list(argv), env=env or {}, make=make, program=world.release.root)


def answers_of(tmp_path, line: str, mode: int = 0o600, **more):
    found = tmp_path / "answers.json"
    found.write_text(json.dumps({"name": "studio", "shared": {"who": "no"}, "server": line,
                                 "bot": {"token": TOKEN}, "owner": 7, "folders": ["~/Documents"], "pin": PIN,
                                 "login": {"how": "later"}} | more))
    found.chmod(mode)
    return str(found)


def test_the_arguments_name_one_thing_to_do():
    assert main.arguments(["--change", "bot"]).kind == "change:bot"
    assert main.arguments(["--bot-back"]).kind == "bot-back"
    assert main.arguments([]).kind == ""
    assert main.arguments(["--remove", "--purge"]).purge
    for wrong in (["--update", "--remove"], ["--purge"], ["--change", "everything"], ["--rem"]):
        with pytest.raises(SystemExit):
            main.arguments(wrong)


def test_a_file_of_answers_has_to_be_his_alone(tmp_path):
    good = tmp_path / "good.json"
    good.write_text('{"name": "studio"}')
    good.chmod(0o600)
    assert main.answers_file(str(good)) == {"name": "studio"}
    good.chmod(0o640)
    with pytest.raises(Refused, match="chmod 600"):
        main.answers_file(str(good))
    with pytest.raises(Refused, match="cannot be read"):
        main.answers_file(str(tmp_path / "none.json"))
    for name, body, said in (("list.json", "[1]", "holds no answers"), ("text.json", "{oh", "is not JSON")):
        (tmp_path / name).write_text(body)
        (tmp_path / name).chmod(0o600)
        with pytest.raises(Refused, match=said):
            main.answers_file(str(tmp_path / name))


def test_an_older_program_only_removes_or_goes_back(world, capsys):
    installed(world, build="2030-01-01.1")
    assert start(world, "--repair") == 2
    assert "is older than the installed one" in capsys.readouterr().out
    assert start(world, "--remove", "--dry-run") == 0
    assert "Nothing was changed." in capsys.readouterr().out and world.launched == []


@pytest.mark.parametrize("typed, code, kinds", [("y", 0, ["update"]), ("", 3, []), ("<", 3, [])])
def test_an_older_program_asks_first_when_he_can_answer(world, monkeypatch, capsys, typed, code, kinds):
    installed(world, build="2030-01-01.1")
    asked, chosen = [], []
    monkeypatch.setattr(sys, "stdin", SimpleNamespace(isatty=lambda: True))
    monkeypatch.setattr(main, "Terminal", lambda: Terminal(read=lambda prompt: asked.append(prompt) or typed))
    monkeypatch.setattr(text, "ask", lambda setup: chosen.append(setup.kind) or 0)
    assert start(world, "--text") == code
    assert chosen == kinds and len(asked) == 1 and world.launched == []
    assert "older than the installed one" in asked[0] and "sudo vpc setup --back" in asked[0]
    assert ("Nothing was changed." in capsys.readouterr().out) == (code == 3)


def test_a_file_of_answers_hands_over_the_pin_that_a_resumed_run_asks_for(world, tmp_path):
    """28.2: PIN and web password are asked for again after a cut; with a file of answers the file holds them."""
    write(world.root, "var/lib/vpc-setup/state.json", json.dumps(
        {"kind": "new", "state": "broken", "step": 3, "of": 9, "say": "Making /etc/vpc", "direction": "on",
         "user": world.setup().facts["user"]}))
    part = world.part
    part.asks = "pin"

    def secret(id, value):  # noqa: A002
        part.asked.append(("secret", id, value))
        part.asks, part.ended = None, "ok"

    part.secret, part.stop = secret, lambda: setattr(part, "ended", "stopped")
    assert start(world, "--resume", "--answers", answers_of(tmp_path, world.line())) == 0
    assert ("secret", "pin", PIN) in part.asked


def test_a_change_needs_a_setup_that_it_changes(world, capsys):
    assert start(world, "--change", "name") == 2
    assert capsys.readouterr().out.strip() == main.NOT_SET_UP and world.launched == []


def test_a_file_of_answers_runs_to_the_end_without_a_question(world, tmp_path, capsys):
    world.telegram.tell("/start", 7)
    world.part.ended = "ok"
    assert start(world, "--answers", answers_of(tmp_path, world.line())) == 0
    said = capsys.readouterr().out
    assert "done: Making /etc/vpc" in said
    assert [(one.kind, one.answers["name"], one.answers["pin"]) for one in world.launched] == [("new", "studio", PIN)]
    assert not any(secret in said for secret in (TOKEN, PIN, JOIN))


def test_a_file_of_answers_with_a_wrong_value_starts_nothing(world, tmp_path, capsys):
    assert start(world, "--answers", answers_of(tmp_path, world.line(), name="Both")) == 2
    assert capsys.readouterr().out.strip() and world.launched == []


def test_a_dry_run_shows_the_steps_and_no_secret_and_asks_nobody(world, tmp_path, capsys):
    line = world.line()
    assert start(world, "--dry-run", "--answers", answers_of(tmp_path, line)) == 0
    said = capsys.readouterr().out
    assert said.rstrip().endswith("Nothing was changed.") and "1. " in said
    assert not any(secret in said for secret in (TOKEN, TOKEN.partition(":")[2], PIN, JOIN, line))
    assert world.launched == [] and world.telegram.methods() == []


def test_a_dry_run_without_answers_names_what_is_missing(world, capsys):
    assert start(world, "--dry-run") == 0
    assert "<host>" in capsys.readouterr().out


@pytest.fixture
def ways(monkeypatch, world):
    """Which way was taken: a page, the terminal or the window that is there."""
    found = SimpleNamespace(took=[], there=None)
    monkeypatch.setattr(web, "serve", lambda setup: found.took.append("page") or 0)
    monkeypatch.setattr(web, "browser", lambda path: found.took.append(path.read_text()))
    monkeypatch.setattr(text, "ask", lambda setup: found.took.append("terminal") or 0)
    monkeypatch.setattr(second, "find", lambda build: found.there)
    monkeypatch.setattr(main.shutil, "which", lambda name: f"/usr/bin/{name}")
    monkeypatch.setattr(sys, "stdin", SimpleNamespace(isatty=lambda: True))
    monkeypatch.setattr(main.Path, "home", classmethod(lambda cls: world.root))
    return found


@pytest.mark.parametrize(("argv", "env", "took"), [
    ([], {"DISPLAY": ":1"}, "page"),
    ([], {"WAYLAND_DISPLAY": "wayland-0"}, "page"),
    ([], {}, "terminal"),
    ([], {"DISPLAY": "localhost:10", "SSH_CONNECTION": "10.0.0.2 5 10.0.0.1 22"}, "terminal"),
    (["--text"], {"DISPLAY": ":1"}, "terminal"),
])
def test_a_page_at_the_desktop_the_terminal_elsewhere(world, ways, argv, env, took):
    assert start(world, *argv, env=env) == 0
    assert ways.took == [took]


def test_without_a_terminal_and_without_a_desktop_it_says_where_to_start_it(world, ways, monkeypatch, capsys):
    monkeypatch.setattr(sys, "stdin", SimpleNamespace(isatty=lambda: False))
    assert start(world) == 2
    assert ways.took == [] and "docketrun-assist-setup" in capsys.readouterr().out


@pytest.mark.parametrize("way", ["answers", "terminal"])
def test_a_sentence_that_a_step_says_later_is_shown_too(way, capsys):
    """adding-a-pc.md 6: "Waiting until it is done" comes while the step already runs."""
    row = {"n": 1, "state": "running", "say": "Installing"}
    news = [{"rows": [dict(row)], "ended": None}, {"rows": [row | {"line": "Waiting"}], "ended": None},
            {"rows": [row | {"line": "Waiting"}], "ended": "ok", "done": "Done."}]
    setup = SimpleNamespace(refusal=lambda: "", choose=lambda *a: None, seen={}, answers={}, run=lambda: None,
                            plan=lambda given: {}, progress=lambda after, wait: news.pop(0), end=lambda: None)
    told: list = []
    if way == "answers":
        assert main.unattended.run(setup, "", {}) == 0
        told = capsys.readouterr().out.splitlines()
    else:
        assert text._follow(setup, SimpleNamespace(say=lambda *lines: told.extend(lines))) == 0
    assert [line for line in told if "Waiting" in line] == [line for line in told if "Installing: Waiting" in line]
    assert len([line for line in told if "Waiting" in line]) == 1 and len(told) >= 2


@pytest.mark.parametrize("ended, code", [("ok", 0), ("failed", 1), ("stopped", 3)])
def test_a_run_without_a_window_ends_the_root_part(ended, code):
    """Else its unit serves the socket for 30 minutes more, and who waits for the output (ssh, a pipe) hangs that
    long: seen in the test machine, where `--answers` did not come back from a setup that had worked."""
    told: list = []
    setup = SimpleNamespace(refusal=lambda: "", choose=lambda *a: None, seen={}, answers={}, run=lambda: None,
                            plan=lambda given: {}, progress=lambda after, wait: {"rows": [], "ended": ended},
                            end=lambda: told.append("end"))
    assert main.unattended.run(setup, "", {}) == code
    assert told == ["end"]


def test_a_second_start_shows_the_window_that_is_there(world, ways, capsys):
    ways.there = {"url": "http://127.0.0.1:4/#made-up-key"}
    assert start(world, env={"DISPLAY": ":1"}) == 0
    assert len(ways.took) == 1 and "0;url=http://127.0.0.1:4/#made-up-key" in ways.took[0]
    ways.there = {"refused": second.SOMEBODY}
    assert start(world, env={"DISPLAY": ":1"}) == 2
    assert second.SOMEBODY in capsys.readouterr().out and len(ways.took) == 1


def test_an_answer_line_of_another_kind_is_refused(world, tmp_path, capsys):
    assert start(world, "--answers", answers_of(tmp_path, server_line(world.front.sha256, domain="other.org"))) == 2
    assert world.launched == [] and capsys.readouterr().out.strip()
