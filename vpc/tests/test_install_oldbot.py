"""One rule for the bot of before (contracts 28.6): it gets back only what it had before the first setup, it stays off
while another PC uses the same bot, `--bot-back` looks that it stays up, and the end line says what really happened."""
import importlib
import threading

import pytest

from installfakes import Bench
from vpc.install import installed
from vpc.install.answering import Refused

runner = importlib.import_module("vpc.install.run")
UNIT = "/etc/systemd/system/claude-rc-bot.service"
STATES = [(True, True), (False, False), (True, False), (False, True)]         # (enabled, active)
PEER = {"pc-2": {"name": "two", "bot_id": 123456, "page": "mine"}}


@pytest.fixture
def bench(tmp_path, monkeypatch):
    return Bench(tmp_path, monkeypatch)


def _old(bench, enabled: bool, active: bool) -> dict:
    """The bot that was there, in this state, as the first setup finds it."""
    bench.old_bot()
    for folder, on in (("enabled", enabled), ("active", active)):
        if not on:
            (bench.state / folder / "claude-rc-bot").unlink()
    had = {"enabled": enabled, "active": active}
    bench.facts["old_bot_was"] = had
    return had


def _state(bench) -> tuple:
    system = bench.system()
    return "claude-rc-bot" in system["enabled"], "claude-rc-bot" in system["active"]


def _set_up(bench, had: dict) -> None:
    assert bench.run("new").ok
    bench.installed(old_bot_was=had)
    del bench.facts["old_bot_was"]                    # from now on setup.json says it
    bench.facts["before_unit"] = True


def _breaks_after_the_new_bot(monkeypatch):
    real = runner.perform

    def broken(ctx, do, say=lambda line: None):
        real(ctx, do, say)
        if do.say == "Waiting for the bot to answer":
            raise runner.Failed("broken on purpose")

    monkeypatch.setattr(runner, "perform", broken)


@pytest.mark.parametrize("enabled, active", STATES)
def test_a_removal_gives_the_old_bot_back_only_what_it_had(bench, enabled, active):
    _set_up(bench, _old(bench, enabled, active))
    assert bench.run("remove", {}).ok
    assert "old-bot" in bench.path(UNIT).read_text() and _state(bench) == (enabled, active)


@pytest.mark.parametrize("enabled, active", STATES)
def test_a_setup_that_is_put_back_leaves_the_old_bot_as_it_was(bench, monkeypatch, enabled, active):
    _old(bench, enabled, active)
    tree, system = bench.tree(), bench.system()
    _breaks_after_the_new_bot(monkeypatch)
    assert bench.run("new").put_back
    assert bench.tree() == tree and bench.system() == system


@pytest.mark.parametrize("enabled, active", STATES)
def test_a_new_bot_that_does_not_live_gives_way_to_the_old_one_as_it_was(bench, enabled, active):
    _old(bench, enabled, active)
    (bench.state / "bot-token-refused").touch()
    result = bench.run("new")
    assert result.ok, result.error
    assert "old-bot" in bench.path(UNIT).read_text() and _state(bench) == (enabled, active)
    assert any(row[2] == "Your old bot runs again" for row in bench.rows) == active


@pytest.mark.parametrize("why", [{"others_on_bot": True}, {"peers": PEER}])
def test_bot_back_is_refused_while_another_pc_uses_the_bot(bench, why):
    _set_up(bench, _old(bench, True, True))
    bench.facts |= why
    bench.facts["answers"]["bot_id"] = 123456
    before = bench.tree(), bench.system()
    with pytest.raises(Refused, match="Another PC uses this bot"):     # the page and the terminal say it
        bench.plan("bot-back", {})
    with pytest.raises(ValueError):                                     # and the root part catches it
        bench.plan("bot-back", {})
    assert "bot-back" not in [row["what"] for row in installed.menu(bench.facts, bench.release, bench.root)]
    assert (bench.tree(), bench.system()) == before


def test_a_peer_that_is_away_does_not_hold_the_old_bot_off(bench):
    _set_up(bench, _old(bench, True, True))
    bench.facts |= {"peers": {"pc-2": PEER["pc-2"] | {"away": True}}}
    bench.facts["answers"]["bot_id"] = 123456
    assert "bot-back" in [row["what"] for row in installed.menu(bench.facts, bench.release, bench.root)]
    assert bench.run("bot-back", {}).ok and _state(bench) == (True, True)


def test_bot_back_is_not_offered_for_a_bot_that_was_switched_off(bench):
    _set_up(bench, _old(bench, False, False))
    assert "bot-back" not in [row["what"] for row in installed.menu(bench.facts, bench.release, bench.root)]
    with pytest.raises(Refused, match="switched off before the setup"):
        bench.plan("bot-back", {})


@pytest.mark.parametrize("off_at, more, offered", [
    (200, {}, True),
    (50, {}, False),                    # it has joined again since
    (0, {}, False),
    (200, {"bot_back": True}, False),   # the bot of before runs, and it knows nothing of the mark
])
def test_the_menu_offers_to_bring_back_a_pc_that_was_taken_off(bench, off_at, more, offered):
    bench.installed(at=100, **more)
    bench.facts["off_at"] = off_at
    rows = installed.menu(bench.facts, bench.release, bench.root)
    assert (rows[0]["what"] == "repair" and rows[0]["title"] == "Bring this PC back") == offered
    assert [row["what"] for row in rows].count("repair") == offered


def test_bot_back_does_not_make_a_bot_start_with_the_pc_that_did_not(bench):
    _set_up(bench, _old(bench, False, True))
    assert bench.run("bot-back", {}).ok
    assert "old-bot" in bench.path(UNIT).read_text() and _state(bench) == (False, True)


def test_bot_back_with_an_old_bot_that_dies_leaves_ours_running(bench, monkeypatch):
    _set_up(bench, _old(bench, True, True))
    real = runner.perform

    def dies(ctx, do, say=lambda line: None):
        real(ctx, do, say)
        if do.say == "Starting your old bot":                  # Type=simple: systemctl said yes, then it ended
            (bench.state / "active/claude-rc-bot").unlink()

    monkeypatch.setattr(runner, "perform", dies)
    result = bench.run("bot-back", {})
    assert not result.ok and result.put_back and "claude-rc-bot" in result.error
    assert "/opt/vpc" in bench.path(UNIT).read_text() and _state(bench) == (True, True)


@pytest.mark.parametrize("had, others, line", [
    ((True, True), False, "Your old bot runs again, as before."),
    ((False, False), False, "Your old bot stays off, as before."),
    ((True, False), False, "Your old bot does not run now. It starts again with the PC. To start it now: sudo"),
    ((True, True), True, "Your old bot stays off: it would take messages"),
])
def test_the_line_after_a_removal_says_what_the_bot_does(bench, had, others, line):
    bench.installed(old_bot_was=dict(zip(("enabled", "active"), had)))
    bench.facts |= {"before_unit": True, "peers": PEER if others else {}}
    bench.facts["answers"]["bot_id"] = 123456
    now = {"his": True, "enabled": had[0] and not others, "active": had[1] and not others}
    assert line in installed.removed(bench.facts, now)


@pytest.mark.parametrize("fails, line", [("Starting your old bot", "Your old bot did not start: no."),
                                         ("Starting your old bot with the PC",
                                          "Your old bot does not start with the PC: no.")])
def test_a_start_that_failed_is_named_after_the_removal(bench, monkeypatch, fails, line):
    _set_up(bench, _old(bench, True, True))
    real = runner.perform

    def refused(ctx, do, say=lambda line: None):
        if do.say == fails:
            raise runner.Failed("no")
        real(ctx, do, say)

    monkeypatch.setattr(runner, "perform", refused)
    todo, told = bench.plan("remove", {}), []
    assert runner.run(todo, lambda *row: told.append(row), threading.Event(), bench.ctx(), "remove").ok
    rows = [{"say": todo[n - 1].say, "state": state, "line": text} for n, state, text in told]
    said = installed.removed(bench.facts, {"his": True, "enabled": True, "active": fails != "Starting your old bot"}, rows)
    assert line in said and "runs again" not in said
