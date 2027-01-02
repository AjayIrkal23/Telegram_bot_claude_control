"""The bot on its own PC (contracts 26.5): what it asks of it, what it refuses, the GitHub login there, and how the bot starts."""
import asyncio
import json
import os
import subprocess
import sys
import time
from pathlib import Path
from types import SimpleNamespace

import pytest

import agent
import bot
import github
import menu
import pccall
import projects
import serving
from fakechat import INFO
from fakepcs import entry, pcs
from pcs import PCS, Offline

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


# --- this PC, and only this one ---

def test_a_page_asks_nothing_of_another_pc(monkeypatch):
    asked = []
    monkeypatch.setitem(agent.OPS, "info", lambda: asked.append("here"))
    found = pcs(entry("girni"), entry("mercy"), me="girni")
    monkeypatch.setattr(PCS, "me", found.me)
    with pytest.raises(Offline, match="mercy"):
        asyncio.run(pccall.call(found.named("mercy"), "info"))
    assert not asked


def test_an_action_that_does_not_end_is_given_up(monkeypatch):
    async def stuck():
        await asyncio.sleep(30)

    monkeypatch.setitem(agent.OPS, "info", stuck)
    monkeypatch.setattr(pccall, "MORE", 0)
    started = time.monotonic()
    with pytest.raises(Offline):
        asyncio.run(pccall.call(PCS.me, "info", 0.2))
    assert time.monotonic() - started < 5


def test_the_program_of_the_app_runs_only_the_listed_actions(tmp_path):
    """The app starts `python agent.py` (contracts 21): one request, one answer, nothing beside OPS."""
    program = Path(__file__).parent / "agent.py"
    env = {**os.environ, "BOT_ENV": str(tmp_path / "no.env"), "PROJECTS_ROOT": str(tmp_path)}
    (tmp_path / "a b'c").mkdir()

    def ask(op, **args):
        out = subprocess.run([sys.executable, str(program)], input=json.dumps({"op": op, "args": args}), capture_output=True,
                             text=True, env=env, timeout=60, check=True)
        return json.loads(out.stdout.splitlines()[-1])

    assert ask("projects") == {"ok": {"root": str(tmp_path), "names": ["a b'c"]}}
    assert "error" in ask("system", command="id")
    for name in ("../etc", "nothing", "other/a b'c"):
        assert ask("folder", name=name) == {"ok": None}


def test_the_agent_takes_its_two_settings_from_the_env_file(tmp_path, monkeypatch):
    monkeypatch.delenv("BOT_ENV", raising=False)
    monkeypatch.setenv("HOME", str(tmp_path))
    monkeypatch.delenv("PROJECTS_ROOT", raising=False)
    monkeypatch.setenv("CLAUDE_CMD", "from the service")
    monkeypatch.delenv("TELEGRAM_BOT_TOKEN", raising=False)
    env = tmp_path / ".env"
    env.write_text('# comment\nTELEGRAM_BOT_TOKEN=1:x\nPROJECTS_ROOT="/srv/my projects"\nCLAUDE_CMD=claude x\n')
    try:
        agent.read_env(env)
        assert projects.roots() == [Path("/srv/my projects")] and agent.claude_cmd() == ["from", "the", "service"]
        assert "TELEGRAM_BOT_TOKEN" not in os.environ
    finally:
        os.environ.pop("PROJECTS_ROOT", None)


def test_a_reload_takes_the_file_but_not_another_token(tmp_path, monkeypatch):
    env = tmp_path / "bot.env"
    env.write_text("TELEGRAM_BOT_TOKEN=2:new\nDENY_TEXT=Go away.\nPCS=mercy,lab\n")
    monkeypatch.setenv("BOT_ENV", str(env))
    monkeypatch.setenv("TELEGRAM_BOT_TOKEN", "1:old")
    monkeypatch.setenv("DENY_TEXT", "No.")
    monkeypatch.setenv("PCS", "")
    monkeypatch.setenv("ALLOWED_USER_IDS", "7")
    monkeypatch.setattr(PCS, "names", "")
    try:
        agent.load_settings()
        assert os.environ["DENY_TEXT"] == "No."                  # at the start the service's environment wins
        serving.reread()
        assert os.environ["TELEGRAM_BOT_TOKEN"] == "1:old" and os.environ["DENY_TEXT"] == "Go away." and PCS.names == "mercy,lab"
    finally:
        monkeypatch.undo()
        serving.ui.read()


def test_blank_lines_and_comments_of_the_settings_do_not_stop_the_start(tmp_path, monkeypatch):
    """A file that he has edited by hand: systemd passes over these lines, and so has the bot."""
    env = tmp_path / "bot.env"
    env.write_text("# his own\n\nDENY_TEXT=Go away.\n   \n; also a comment\n=nothing\n")
    monkeypatch.setenv("BOT_ENV", str(env))
    monkeypatch.delenv("DENY_TEXT", raising=False)
    try:
        agent.load_settings()
        agent.load_settings(over=True)                          # SIGHUP
        assert os.environ["DENY_TEXT"] == "Go away." and not [key for key in os.environ if key.startswith(("#", ";"))]
    finally:
        os.environ.pop("DENY_TEXT", None)


def test_info_is_plain_json(monkeypatch):
    info = json.loads(json.dumps(asyncio.run(agent.info())))
    assert set(info) == set(INFO) and 0 < info["free_gb"] <= info["total_gb"]
    assert 0 <= info["disk_pct"] <= 100 and 0 < info["since"] <= time.time()


# --- how the bot starts ---

def test_what_a_start_wakes_is_woken_once_and_when_this_pc_listens(monkeypatch):
    seen = []

    async def set_my_commands(commands):
        seen.append([name for name, _ in commands])

    async def woken(app):
        seen.append("woken")

    monkeypatch.setattr(menu, "PCS", pcs(entry("girni", guard=True, host="")))
    app = SimpleNamespace(bot=SimpleNamespace(set_my_commands=set_my_commands), bot_data={}, chat_data={})

    async def run():
        listening, left = serving.hooks(menu.on_listen, woken)
        left(app)                               # a PC that stands by wakes nothing
        assert seen == [] and app.bot_data["listening"] is False
        await listening(app, True)
        await listening(app, False)
        left(app)
        await listening(app, True)

    asyncio.run(run())
    commands = ["start", "projects", "sessions", "guard", "status"]
    assert seen == [commands, "woken", commands] and app.bot_data["listening"]


def test_the_application_is_built_without_an_updater():
    app = bot.build(serving.builder("123456789:" + "T" * 35))
    assert app.updater is None and app.post_init is None
