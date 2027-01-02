"""A run that is cut, or whose new bot does not live, leaves the bot of before as that run found it (contracts 28.6),
not as the first setup did; `--bot-back` that is cut anywhere is put back whole."""
import importlib
import json

import pytest

from installfakes import Bench
from test_install_oldbot import UNIT, _old, _set_up, _state
from test_install_world import Programs, looked, made_pc, old_bot, write

runner = importlib.import_module("vpc.install.run")
OFF, ON = (False, False), (True, True)                              # (enabled, active)


@pytest.fixture
def bench(tmp_path, monkeypatch):
    return Bench(tmp_path, monkeypatch)


def _cut(monkeypatch) -> list:
    """The run breaks right after the step that stands in the list."""
    real, at = runner.perform, [None]

    def broken(ctx, do, say=lambda line: None):
        real(ctx, do, say)
        if do is at[0]:
            raise runner.Failed("broken on purpose")

    monkeypatch.setattr(runner, "perform", broken)
    return at


def _switched(bench, enabled: bool, active: bool) -> None:
    """He switched the old bot on or off by hand; the next run finds it so."""
    for folder, on in (("enabled", enabled), ("active", active)):
        path = bench.state / folder / "claude-rc-bot"
        path.touch() if on else path.unlink(missing_ok=True)
    bench.facts["old_bot_now"] = {"enabled": enabled, "active": active}


@pytest.mark.parametrize("first, now", [(OFF, OFF), (OFF, ON), (ON, OFF)])
def test_a_later_update_leaves_the_old_bot_as_it_found_it(bench, monkeypatch, first, now):
    refused = bench.state / "bot-token-refused"
    had = _old(bench, *first)
    refused.touch()                                             # the new bot of the first setup did not live
    _set_up(bench, had)
    refused.unlink()
    bench.facts["bot"] = {"folder": "/home/u/old-bot", "env": "/home/u/old-bot/.env"}
    _switched(bench, *now)
    cut, todo = _cut(monkeypatch), bench.plan("update", {})
    for step in (one for one in todo if not one.soft):
        cut[0] = step
        assert bench.run("update", {}, todo=todo).put_back, step.say
        assert "old-bot" in bench.path(UNIT).read_text() and _state(bench) == now, step.say
    refused.touch()                                             # and no cut, but again a new bot that does not live
    assert bench.run("update", {}).ok
    assert "old-bot" in bench.path(UNIT).read_text() and _state(bench) == now


def test_bot_back_that_is_cut_anywhere_is_put_back_whole(bench, monkeypatch):
    _set_up(bench, _old(bench, *ON))
    cut, todo = _cut(monkeypatch), bench.plan("bot-back", {})
    before = bench.tree(), bench.system()
    for step in todo:
        cut[0] = step
        assert bench.run("bot-back", {}, todo=todo).put_back, step.say
        assert (bench.tree(), bench.system()) == before, step.say


def test_the_facts_read_how_the_old_bot_is_now_also_after_the_first_setup(tmp_path):
    root = made_pc(tmp_path / "pc")
    old_bot(root)
    write(root, "etc/vpc/setup.json", json.dumps({"build": "1", "old_bot_was": {"enabled": False, "active": False}}))
    programs = Programs(**{"systemctl is-enabled claude-rc-bot": "enabled",
                           "systemctl is-active claude-rc-bot": "active"})
    assert looked(root, programs)["old_bot_now"] == {"enabled": True, "active": True}
