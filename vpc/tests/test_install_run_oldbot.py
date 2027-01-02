"""The old bot and the new one (contracts 28.6): when the old one runs again, the chat, `last` and the last page say so
and its menu is left alone; a bot that the setup dressed writes its own menu last; and setup.json keeps how the old
one was found by the first setup."""
import importlib
import json
import threading
from types import SimpleNamespace

import pytest
from installfakes import Bench
from test_install_verify import Fake, rows
from test_install_world import Programs, looked, made_pc, old_bot, write

from vpc.install import botcheck, serve, state, verify
from vpc.install.ctx import Failed
from vpc.install.probes import Probes

runner = importlib.import_module("vpc.install.run")
AGAIN = "The new bot did not start. Your old bot runs again."
# it was enabled and did not run: nobody switched it off, so the line says how to start it (28.6)
DIED = ("girni is set up. The new bot did not start. Your old bot does not run. To start it: sudo systemctl enable --now "
        "claude-rc-bot.")
RESTART = {"name": "claude-rc-bot", "do": "restart", "ours": True}


@pytest.fixture
def bench(tmp_path, monkeypatch):
    return Bench(tmp_path, monkeypatch)


@pytest.fixture(autouse=True)
def fresh():
    verify.ROWS.clear()
    verify._about.clear()
    yield
    verify.make = Probes


def _setup(bench) -> dict:
    return json.loads(bench.path("/etc/vpc/setup.json").read_text())


def _old_one_comes_back(bench, active: bool):
    bench.old_bot()
    bench.facts["old_bot_was"] = {"enabled": True, "active": active}
    if not active:
        (bench.state / "active/claude-rc-bot").unlink()
    (bench.state / "bot-token-refused").touch()         # the new bot does not live
    ctx = bench.ctx()
    result = bench.run("new", ctx=ctx)
    assert result.ok, result.error
    return ctx, [one[0] for one in bench.told], [one[-1] for one in bench.told if one[0] == "say"]


def test_the_old_bot_that_runs_again_is_said_and_keeps_its_menu(bench):
    ctx, called, said = _old_one_comes_back(bench, active=True)
    assert said == [f"girni is set up. {AGAIN}"] and "dress" not in called
    assert _setup(bench)["last"]["say"] == f"girni is set up. {AGAIN}" and ctx.old_bot_back


def test_an_old_bot_that_did_not_run_is_not_said_to_run(bench):
    ctx, called, said = _old_one_comes_back(bench, active=False)
    assert said == [DIED] and "dress" not in called                                             # nothing answers /start
    assert _setup(bench)["last"]["say"] == DIED and not ctx.old_bot_back


@pytest.mark.parametrize("active", [True, False])
def test_a_bot_of_before_that_came_back_is_not_waited_for_again(bench, active):
    _old_one_comes_back(bench, active)                  # it never writes the sign that the wait looks for
    why = [row[2] for row in bench.rows if row[2] in (botcheck.NOT_STARTED, botcheck.NO_TOKEN)]
    assert why == [botcheck.NO_TOKEN]                   # said by the one look that brought the old bot back


def test_an_old_bot_that_dies_a_moment_after_its_start_is_not_said_to_run(bench):
    (bench.state / "old-dies").touch()
    ctx, _, said = _old_one_comes_back(bench, active=True)
    assert said == [DIED] and not ctx.old_bot_back


@pytest.mark.parametrize("active", [True, False])
def test_the_rows_that_did_nothing_say_that_they_were_left_out(bench, active):
    _old_one_comes_back(bench, active)
    last = {n: line for n, state_, line in bench.rows if state_ == "running"}
    idle = ("Setting the menu of the bot", "Starting the bot again, so that its own menu is the last",
            "Waiting for the bot once more")
    said = [last[n] for n, do in enumerate(bench.plan("new"), 1) if do.say in idle]
    assert said == ["Left out: your old bot is back."] * 3


def test_the_last_page_says_that_the_old_bot_runs_again(monkeypatch):
    found = rows(monkeypatch, Fake(), facts={"old_bot_back": True})["bot"]
    assert (found["state"], found["why"]) == ("fails", AGAIN)
    assert verify.one("bot")["why"] == AGAIN                    # [Try again] says the same


def test_the_socket_tells_the_last_page_about_the_old_bot(monkeypatch):
    asked = []
    monkeypatch.setattr(verify, "tests", lambda facts, answers: asked.append(facts) or [])
    ctx = SimpleNamespace(old_bot_back=True, log=None)
    serve.Running("new", ctx, {"desktop": "none"}, {}, []).tests()
    assert asked == [{"desktop": "none", "old_bot_back": True}]


def test_the_bot_starts_once_more_after_it_was_dressed(bench, monkeypatch):
    order, real = [], runner.perform

    def watching(ctx, do, say=lambda line: None):
        real(ctx, do, say)
        if do.call == "dress" or do.args.get("do") == "restart" and do.args.get("name") == "claude-rc-bot":
            order.append(do.call)

    monkeypatch.setattr(runner, "perform", watching)
    assert bench.run("new").ok
    assert order == ["service", "dress", "service"]


def test_the_first_setup_notes_how_the_old_bot_was_and_later_runs_keep_it(bench):
    had = {"enabled": True, "active": False}
    bench.old_bot()
    bench.facts["old_bot_was"] = had
    assert bench.run("new").ok and _setup(bench)["old_bot_was"] == had
    bench.installed(old_bot_was=had)
    bench.facts["old_bot_was"] = {"enabled": False, "active": False}
    assert bench.run("repair", {}).ok
    assert _setup(bench)["old_bot_was"] == had


def test_the_facts_read_how_the_old_bot_is(tmp_path):
    root = made_pc(tmp_path / "pc")
    old_bot(root)
    programs = Programs(**{"systemctl is-enabled claude-rc-bot": "enabled"})     # not active
    assert looked(root, programs)["old_bot_was"] == {"enabled": True, "active": False}
    write(root, "etc/vpc/setup.json", json.dumps({"build": "1", "old_bot_was": {"enabled": False, "active": False}}))
    found = looked(root, programs)
    assert "old_bot_was" not in found and found["installed"]["old_bot_was"] == {"enabled": False, "active": False}


HAD = {"enabled": True, "active": True}


def _noted(bench):
    return (state.read_state(bench.root) or {}).get("old_bot_was")


def _cannot(monkeypatch, *says):
    """These steps fail, and every start of the old bot."""
    real = runner.perform

    def broken(ctx, do, say=lambda line: None):
        starts = do.args.get("do") == "start" or do.say.endswith(", on the way back") and do.args.get("do") == "restart"
        if do.say in says or (starts and do.args.get("name") == "claude-rc-bot"):
            raise Failed("it does not start")
        real(ctx, do, say)

    monkeypatch.setattr(runner, "perform", broken)


def test_an_old_bot_that_no_way_back_could_start_stays_noted(bench, monkeypatch):
    bench.old_bot()
    bench.facts["old_bot_was"] = HAD
    _cannot(monkeypatch, "Noting the result")
    assert not bench.run("new").put_back
    assert not runner.resume(bench.ctx(), [], lambda *row: None, threading.Event(), back=True).put_back
    assert not bench.ctx().journal.open() and _noted(bench) == HAD


def test_a_way_back_that_works_leaves_nothing_noted(bench, monkeypatch):
    bench.old_bot()
    bench.facts["old_bot_was"] = HAD
    real = runner.perform

    def broken(ctx, do, say=lambda line: None):
        if do.say == "Noting the result":
            raise Failed("broken on purpose")
        real(ctx, do, say)

    monkeypatch.setattr(runner, "perform", broken)
    assert bench.run("new").put_back and not _noted(bench)


@pytest.mark.parametrize("starts", [False, True])
def test_a_removal_keeps_the_note_only_while_the_old_bot_lacks_what_it_had(bench, monkeypatch, starts):
    bench.old_bot()
    bench.facts["old_bot_was"] = HAD
    assert bench.run("new").ok and _noted(bench) == HAD
    bench.installed(old_bot_was=HAD)
    bench.facts["before_unit"] = True
    if not starts:
        _cannot(monkeypatch)
    assert bench.run("remove", {}).ok
    assert _noted(bench) == (None if starts else HAD)


def test_the_facts_take_the_note_over_what_the_old_bot_is_now(tmp_path):
    root = made_pc(tmp_path / "pc")
    old_bot(root)
    write(root, "var/lib/vpc-setup/state.json", json.dumps({"old_bot_was": HAD}))
    assert looked(root, Programs())["old_bot_was"] == HAD
