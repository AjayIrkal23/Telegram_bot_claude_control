"""Two PCs: the list of them, the call through ssh, the GitHub login on a PC, and which PC listens to Telegram."""
import asyncio
import json
import os
import signal
import time
from pathlib import Path
from types import SimpleNamespace

import pytest
from telegram.error import Conflict

import agent
import github
import lead
import pcs
from bot import set_commands
from fakechat import INFO
from pcs import Offline, Pc, read_pcs

# --- GitHub: a one-time code for the phone ---

FAKE_GH = """#!/bin/sh
case "$1 $2" in
  "auth login")
    echo "! First copy your one-time code: AB12-CD34"
    echo "Open this URL to continue in your web browser: https://github.com/login/device"
    echo "$@" > "$HOME/asked"
    while [ ! -e "$HOME/entered" ]; do sleep 0.1; done
    grep -q good "$HOME/entered" || { echo "authorization was denied"; exit 1; }
    touch "$HOME/token" ;;
  "auth setup-git") ;;
  "api user") [ -e "$HOME/token" ] && echo octo || { echo "please run:  gh auth login" >&2; exit 4; } ;;
esac
"""


def test_github_login_against_a_fake_gh(tmp_path, monkeypatch):
    """Real tmux and login shell: the code comes out, waiting ends when he entered it, and a refusal is told."""
    (tmp_path / ".local/bin").mkdir(parents=True)
    fake = tmp_path / ".local/bin/gh"
    fake.write_text(FAKE_GH)
    fake.chmod(0o755)
    (tmp_path / ".zshrc").touch()                                               # without one zsh asks its questions for new users
    monkeypatch.setenv("HOME", str(tmp_path))
    monkeypatch.setattr(github, "GH", str(fake))
    monkeypatch.setenv("GITHUB_SCOPES", "workflow,delete_repo")

    async def run():
        assert await github.user() == ""
        assert await github.start() == "AB12-CD34"
        assert await github.result("AB12-CD34", 1) == "pending" and await github.result("ZZ99-ZZ99", 1) == "gone"
        (tmp_path / "entered").write_text("good")
        assert await github.result("AB12-CD34", 10) == "ok" and await github.user() == "octo"
        asked = (tmp_path / "asked").read_text()
        assert "--insecure-storage" in asked and "--scopes workflow,delete_repo" in asked and "logout" not in asked
        (tmp_path / "entered").write_text("no")
        await github.start()
        assert await github.result("AB12-CD34", 10) == "failed" and "denied" in await github.screen()
        assert await agent.sessions.list_sessions() == []                       # never listed as a project session

    asyncio.run(run())


# --- the list of PCs and the way to the other one ---

def test_read_pcs():
    on_mercy = read_pcs("mercy, girni=docketrun@10.0.0.2:Documents/bot", "mercy")
    assert on_mercy == [Pc(0, "mercy", True), Pc(1, "girni", False, "docketrun@10.0.0.2", "Documents/bot")]
    on_girni = read_pcs("mercy,girni", "girni")
    assert [pc.here for pc in on_girni] == [False, True] and [pc.index for pc in on_girni] == [0, 1]
    assert read_pcs("", "")[0].here
    with pytest.raises(SystemExit):
        read_pcs("mercy,girni", "gurni")
    with pytest.raises(Offline):                                                # girni has no address of mercy
        asyncio.run(on_girni[0].call("info"))


def test_call_through_ssh_runs_the_agent_there(tmp_path, monkeypatch):
    """`sh` in place of ssh: it drops the address and runs the same command line on this PC, in a process of its own."""
    monkeypatch.setattr(pcs, "SSH", ["sh", "-c", 'cd && eval "$2"', "ssh"])
    docs, code = tmp_path / "Documents", tmp_path / "Documents" / "CODE_FILES"
    monkeypatch.setenv("PROJECTS_ROOT", f"{code}:{docs}")
    for made in (code / "new app", docs / "a b'c", docs / "new app"):
        made.mkdir(parents=True)
    girni = Pc(1, "girni", False, "user@host", str(Path(__file__).parent))
    listing = asyncio.run(girni.call("projects"))                               # both folders, CODE_FILES itself is no project
    assert listing == {"root": f"{code} and {docs}", "names": ["new app", "Documents/a b'c", "Documents/new app"]}
    for name, path in (("new app", code / "new app"), ("Documents/new app", docs / "new app"), ("", Path.home())):
        assert asyncio.run(girni.call("folder", name=name))["path"] == str(path)
    found = asyncio.run(girni.call("find", key=agent.mark("Documents/a b'c")))  # a button, looked up again over there
    assert found == {"path": str(docs / "a b'c"), "label": "a b'c", "session": None}
    for name in ("../etc", "Documents/..", "Documents/nothing", "other/new app"):
        assert asyncio.run(girni.call("folder", name=name)) is None
    with pytest.raises(RuntimeError, match="system"):                           # not in the list of actions
        asyncio.run(girni.call("system", command="id"))


def test_a_pc_that_does_not_answer_is_offline(monkeypatch):
    girni = Pc(1, "girni", False, "user@host")
    monkeypatch.setattr(pcs, "SSH", ["sh", "-c", "exit 255"])                   # what ssh does when it gets no connection
    with pytest.raises(Offline, match="girni"):
        asyncio.run(girni.call("info"))
    monkeypatch.setattr(pcs, "SSH", ["sh", "-c", "exec sleep 30"])
    t0 = time.monotonic()
    with pytest.raises(Offline):
        asyncio.run(girni.call("info", 0.3))
    assert time.monotonic() - t0 < 5
    monkeypatch.setattr(pcs, "SSH", ["sh", "-c", "echo no such file >&2; exit 1"])
    with pytest.raises(RuntimeError, match="no such file"):
        asyncio.run(girni.call("info"))


def test_the_agent_takes_its_two_settings_from_the_env_file(tmp_path, monkeypatch):
    monkeypatch.delenv("PROJECTS_ROOT", raising=False)
    monkeypatch.setenv("CLAUDE_CMD", "from the service")
    monkeypatch.delenv("TELEGRAM_BOT_TOKEN", raising=False)
    env = tmp_path / ".env"
    env.write_text('# comment\nTELEGRAM_BOT_TOKEN=1:x\nPROJECTS_ROOT="/srv/my projects"\nCLAUDE_CMD=claude x\n')
    try:
        agent.read_env(env)
        assert agent.roots() == [Path("/srv/my projects")] and agent.claude_cmd() == ["from", "the", "service"]
        assert "TELEGRAM_BOT_TOKEN" not in os.environ
    finally:
        os.environ.pop("PROJECTS_ROOT", None)


def test_info_is_plain_json(monkeypatch):
    info = json.loads(json.dumps(asyncio.run(agent.info())))
    assert set(info) == set(INFO) and 0 < info["free_gb"] <= info["total_gb"]


# --- who listens ---

class FakeUpdater:
    def __init__(self):
        self.running, self.started = False, []

    async def start_polling(self, **kw):
        self.running = True
        self.started.append(kw)

    async def stop(self):
        self.running = False


async def nothing_waits(**_):
    return ()


def listener(here_first: bool):
    app = SimpleNamespace(updater=FakeUpdater(), bot=SimpleNamespace(get_updates=nothing_waits))
    return lead.Listener(app, [Pc(0, "mercy", here_first), Pc(1, "girni", not here_first)]), app.updater


def test_the_second_pc_listens_only_while_the_first_is_silent(monkeypatch):
    girni, updater = listener(here_first=False)
    age = [5.0]
    monkeypatch.setattr(lead, "silent_for", lambda: age[0])

    async def run():
        await girni.step()
        assert not updater.running
        age[0] = lead.SILENT + 1                                                # mercy is switched off
        await girni.step()
        assert updater.running and updater.started[0]["drop_pending_updates"] is False   # his /start still gets its answer
        age[0] = 2.0                                                            # mercy is back
        await girni.step()
        assert not updater.running

        age[0] = 999.0                                                          # only the way between the two is broken
        await girni.step()
        girni.on_error(Conflict("terminated by other getUpdates request"))      # Telegram says that mercy listens
        await girni.step()
        assert not updater.running
        girni.hold = time.monotonic()                                           # later it tries again
        await girni.step()
        assert updater.running

    asyncio.run(run())


def test_the_first_pc_always_listens_and_tells_the_others(monkeypatch):
    mercy, updater = listener(here_first=True)
    heard, beats = [["girni"]], []

    async def beat(_):
        beats.append(1)
        return heard[0]

    monkeypatch.setattr(lead, "beat", beat)
    monkeypatch.setattr(lead, "CHECK", -1)                                      # no pause for girni to stop in this test

    async def run():
        await mercy.step()
        assert updater.running and beats
        heard[0] = []                                                           # girni is switched off
        await mercy.step()
        mercy.on_error(Conflict("girni was still listening"))
        await mercy.step()
        assert updater.running and len(updater.started) == 1 and len(beats) == 3

    asyncio.run(run())


def test_the_command_menu_is_set_when_the_bot_starts(monkeypatch):
    """lead.run does not use run_polling(), so it calls the post_init of the application itself."""
    made = []

    class FakeApp:
        updater = FakeUpdater()
        post_init = staticmethod(set_commands)

        async def initialize(self):
            made.append("initialize")

        async def start(self):
            made.append("start")

        async def stop(self):
            made.append("stop")

        async def shutdown(self):
            made.append("shutdown")

    async def set_my_commands(commands):
        made.append([name for name, _ in commands])

    async def run():
        app = FakeApp()
        app.bot = SimpleNamespace(set_my_commands=set_my_commands, get_updates=nothing_waits)
        asyncio.get_running_loop().call_later(0.2, os.kill, os.getpid(), signal.SIGTERM)
        await lead.run(app, [Pc(0, "mercy", True)])

    asyncio.run(run())
    assert made == ["initialize", ["start", "projects", "sessions", "guard"], "start", "stop", "shutdown"]


def test_beat_reaches_the_file_that_the_other_pc_looks_at(tmp_path, monkeypatch):
    monkeypatch.setenv("HOME", str(tmp_path))
    assert lead.silent_for() == float("inf")
    monkeypatch.setattr(pcs, "SSH", ["sh", "-c", 'cd && eval "$2"', "ssh"])
    others = [Pc(0, "mercy", True), Pc(1, "girni", False, "user@host"), Pc(2, "nowhere", False)]
    assert asyncio.run(lead.beat(others)) == ["girni"]
    assert (Path(tmp_path) / lead.MARK).exists() and lead.silent_for() < 5
