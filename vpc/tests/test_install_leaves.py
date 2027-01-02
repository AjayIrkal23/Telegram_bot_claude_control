"""What a removal leaves behind and what it must not take (contracts 28.6): the kept unit of the old bot, the copies of
the program, the data of a setup that is there again, and linger while a tmux of his runs."""
import importlib
from types import SimpleNamespace

import pytest

from installfakes import BUILD, Bench
from test_install_deb import _fill, _purge_list, package, pc  # noqa: F401 - fixtures of the package's scripts
from vpc.install import calls_root, installed

runner = importlib.import_module("vpc.install.run")
UNIT = "/etc/systemd/system/claude-rc-bot.service"
BEFORE = "/var/lib/vpc-setup/before"
NEWER = "[Service]\nWorkingDirectory=/home/u/newer-bot\n"


@pytest.fixture
def bench(tmp_path, monkeypatch):
    return Bench(tmp_path, monkeypatch)


def _setup_and_removal(bench, **told):
    assert bench.run("new").ok
    bench.installed()
    bench.facts["before_unit"] = True
    result = bench.run("remove", told)
    assert result.ok, result.error


def test_a_removal_deletes_the_kept_unit_so_the_next_setup_keeps_the_one_of_then(bench):
    bench.old_bot()
    _setup_and_removal(bench)
    assert not bench.path(BEFORE).exists()
    bench.put(UNIT, NEWER)                                          # he changed it afterwards
    bench.facts.update(installed=None, bot={"folder": "/home/u/newer-bot"})
    bench.facts.pop("answers")
    _setup_and_removal(bench)
    assert bench.path(UNIT).read_text() == NEWER


@pytest.mark.parametrize("cut", ["Removing /etc/vpc", "Removing /opt/vpc"])
def test_a_removal_broken_off_late_still_knows_of_the_old_bot(bench, monkeypatch, cut):
    """The line after [Finish removing] asks whether the kept unit's folder is there."""
    bench.old_bot()
    assert bench.run("new").ok
    bench.installed()
    bench.facts["before_unit"] = True
    real = runner.perform

    def broken(ctx, do, say=lambda line: None):
        real(ctx, do, say)
        if do.say == cut:
            raise runner.Failed("broken on purpose")

    monkeypatch.setattr(runner, "perform", broken)
    assert not bench.run("remove", {}).ok
    bench.facts["before_unit"] = bench.path(BEFORE).is_dir()        # as a window that is opened again reads it
    now = {"his": False, "enabled": True, "active": True}           # so that only the kept folder speaks for his unit
    assert "Your old bot runs again" in installed.removed(bench.facts, now)


def test_a_removal_after_staging_deletes_the_kept_unit_too(bench):
    bench.old_bot()
    bench.put(f"{BEFORE}/claude-rc-bot.service", "old\n")
    bench.installed(staging=True)
    bench.facts["before_unit"] = True
    assert bench.run("remove", {}).ok
    assert not bench.path(BEFORE).exists() and "old-bot" in bench.path(UNIT).read_text()


def test_the_copies_of_the_program_go_with_the_very_last_step(bench):
    """Until then a broken-off removal finds its own version only there."""
    assert bench.run("new").ok
    bench.put("/var/lib/vpc-setup/release-2026-12-20.1/release.json", "{}")
    bench.installed()
    bench.facts["registered"] = True
    (bench.state / "pkg/docketrun-assist").touch()
    todo = bench.plan("remove", {})
    assert todo[-1].call == "releases_gone" and bench.path(f"/var/lib/vpc-setup/release-{BUILD}").is_dir()
    assert bench.run("remove", {}).ok
    assert not list(bench.path("/var/lib/vpc-setup").glob("release-*"))
    assert not [do for do in bench.plan("remove", {"purge": True}) if do.call == "releases_gone"]   # purge took all


@pytest.mark.parametrize("server", [["-L", "claude-rc"], [], ["-L", "vpc-term"]])
def test_linger_stays_while_a_tmux_of_his_runs(bench, monkeypatch, server):
    ctx = bench.ctx()
    calls_root.call(ctx, "linger", {"on": True})
    monkeypatch.setattr(ctx, "as_user", lambda argv, **more: SimpleNamespace(
        returncode=0 if argv == ["tmux", *server, "ls"] else 1), raising=False)
    calls_root.call(ctx, "linger", {"on": False})
    assert bench.system()["linger"]


def test_purge_after_a_new_setup_with_the_script_takes_nothing_of_it(pc):  # noqa: F811
    """.deb, removal, install.sh, `apt purge`: the list of the old removal names what the new setup uses."""
    folders = _fill(pc)
    _purge_list(pc, False)
    pc.set_up()
    assert pc.script("postrm", "purge").returncode == 0
    for one in folders["ours"] + ["var/lib/vpc-setup"]:
        assert (pc.top / one).exists(), one
