"""The GitHub login from the chat: the one-time code, how it ends, and when he has left the page."""
import asyncio

import panel
from fakechat import FRESH, Chat


async def on_pc(chat: Chat, name: str) -> None:
    await chat.command("/start")
    await chat.tap(name)


async def finish_waiting() -> None:
    await asyncio.gather(*panel.TASKS)


def test_github_login_with_a_code_to_copy(two):
    async def run():
        gate = asyncio.Event()

        async def waiting():
            await asyncio.wait_for(gate.wait(), 5)
            return {"state": "ok", "user": "octo", "screen": ""}

        two[1].answers |= {"github": "", "github_login": {"code": "AB12-CD34", "screen": ""}, "github_result": lambda code: waiting()}
        chat = Chat()
        await on_pc(chat, "girni")
        await chat.tap("Log in to GitHub")
        assert "AB12-CD34" in chat.text() and "It runs out in 15 minutes." in chat.text()
        assert chat.button("Copy code").copy_text.text == "AB12-CD34"
        assert chat.button("Open GitHub").url == "https://github.com/login/device"
        gate.set()
        await finish_waiting()
        assert "✓ Logged in as octo" in chat.text() and chat.labels() == ["‹ girni"]
        assert two[1].did("github_result") == [{"code": "AB12-CD34"}] and two[0].did("github_login") == []

    asyncio.run(run())


def test_a_github_login_that_ends_while_he_is_elsewhere(two):
    async def run():
        gate = asyncio.Event()

        async def waiting():
            await asyncio.wait_for(gate.wait(), 5)
            return {"state": "failed", "user": None, "screen": "authorization was denied"}

        two[1].answers |= {"github": "old", "info": {**FRESH, "github": "old"}, "github_result": lambda code: waiting(),
                           "github_login": {"code": "AB12-CD34", "screen": ""}}
        chat = Chat()
        await on_pc(chat, "girni")
        await chat.tap("GitHub")
        assert "● Logged in as old" in chat.text()
        await chat.tap("Log in again")
        await chat.tap("‹ girni")
        gate.set()
        await finish_waiting()
        note, = chat.notes()
        assert chat.text(note) == "✕ The GitHub login on girni did not work." and "Sessions" in chat.text()

    asyncio.run(run())


def test_a_github_code_he_never_saw_is_not_waited_for(two):
    async def run():
        gate = asyncio.Event()

        async def asking():
            await asyncio.wait_for(gate.wait(), 5)
            return {"code": "AB12-CD34", "screen": ""}

        two[0].answers |= {"github": "", "github_login": lambda: asking()}
        chat = Chat()
        await on_pc(chat, "mercy")
        await chat.tap("GitHub")
        login = asyncio.create_task(chat.tap("Log in"))
        await chat.until(lambda: two[0].did("github_login") == [{}])
        await chat.tap("‹ mercy")                             # gone before the code arrived
        gate.set()
        await login
        await finish_waiting()
        assert two[0].did("github_result") == [] and chat.notes() == []

    asyncio.run(run())


def test_github_that_gives_no_code_or_no_answer(two):
    async def run():
        two[0].answers |= {"github": None, "github_login": {"code": None, "screen": "gh: no network"}}
        chat = Chat()
        await on_pc(chat, "mercy")
        await chat.tap("GitHub")
        assert "○ GitHub did not answer." in chat.text() and chat.labels() == ["↻ Try again", "Log in", "‹ mercy"]
        await chat.tap("Log in")
        assert "✕ gh printed no code." in chat.text() and "no network" in chat.text()

    asyncio.run(run())
