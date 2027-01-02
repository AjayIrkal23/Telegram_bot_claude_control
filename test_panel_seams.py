"""What the panel does for the sessions and the logins: a start that waits again for a GitHub code, a tmux that refuses."""
import asyncio

import agent
import bot
import sessions
from fakechat import INFO, Chat
from fakefiles import app_of
from test_github_restart import IN, Login, on_code_page, stopped


def test_the_start_of_the_bot_waits_again_for_a_github_code(two):
    async def run():
        chat, login = Chat(), Login(two[0])
        await on_code_page(chat, login)
        await stopped()
        login.say = IN

        async def commands(_):
            pass
        chat.set_my_commands = commands
        await bot.on_start(app_of(chat))
        await chat.until(lambda: "✓ Logged in as octo" in chat.text())

    asyncio.run(run())


def test_a_tmux_that_refuses_leaves_the_card_and_the_page(two):
    async def run():
        two[0].answers["info"] = {**INFO, "sessions": None}
        chat = Chat()
        await chat.command("/start")
        assert "sessions could not be read · 19 of 31 GB free" in chat.text()     # one line each with two PCs (ui-chat.md 2)
        await chat.tap("mercy")
        assert "Sessions: could not be read" in chat.text() and "GitHub" in chat.labels()

    asyncio.run(run())


def test_the_info_of_a_pc_is_had_when_its_tmux_refuses(monkeypatch, tmp_path):
    async def refuses():
        raise RuntimeError("tmux: error connecting to /tmp/x (Permission denied)")

    async def user(timeout: float = 5.0):
        return "octo"

    monkeypatch.setattr(sessions, "list_sessions", refuses)
    monkeypatch.setattr(agent.gh, "user", user)
    monkeypatch.setattr(agent, "AGENT_JSON", tmp_path / "none")
    assert asyncio.run(agent.info())["sessions"] is None
