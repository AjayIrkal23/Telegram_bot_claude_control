"""The GitHub login from the chat: the one-time code, how it ends, and when he has left the page."""
import asyncio
from types import SimpleNamespace

import pytest
from telegram.error import NetworkError

import github
import github_ui
import panel
import tasks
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

        two[1].here = True                                      # the bot works on the PC that it runs on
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

        two[1].here = True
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


def test_a_result_that_cannot_be_had_is_said(two):
    """Nobody waits for it: without this the code would stand on the page for ever."""
    async def run():
        two[0].answers |= {"github": "", "github_login": {"code": "AB12-CD34", "screen": ""},
                           "github_result": RuntimeError("tmux on this PC does not answer.")}
        chat = Chat()
        await on_pc(chat, "mercy")
        await chat.tap("GitHub")
        await chat.tap("Log in")
        await finish_waiting()
        assert "✕ The login did not work." in chat.text() and "tmux on this PC does not answer." in chat.text()

    asyncio.run(run())


def test_a_pc_that_goes_silent_is_not_said_to_have_let_the_code_run_out(two, monkeypatch):
    monkeypatch.setattr(github_ui, "VALID", 0.3)
    monkeypatch.setattr(github_ui, "RETRY", 0.1, raising=False)

    async def run():
        two[1].here = True
        two[1].answers |= {"github": "", "github_login": {"code": "AB12-CD34", "screen": ""}}       # no answer to github_result
        chat = Chat()
        await on_pc(chat, "girni")
        await chat.tap("Log in to GitHub")
        await finish_waiting()
        assert "✕ Does not answer." in chat.text() and "ran out" not in chat.text()

    asyncio.run(run())


@pytest.mark.parametrize("elsewhere", [False, True])
def test_a_code_that_a_newer_login_has_replaced(two, elsewhere):
    """He has begun another one in the app: the code on this page is worth nothing, and no message beside the panel is needed for that."""
    async def run():
        gate = asyncio.Event()

        async def waiting():
            await asyncio.wait_for(gate.wait(), 5)
            return {"state": "gone", "user": None, "screen": ""}

        two[0].answers |= {"github": "", "github_login": {"code": "AB12-CD34", "screen": ""}, "github_result": lambda code: waiting()}
        chat = Chat()
        await on_pc(chat, "mercy")
        await chat.tap("GitHub")
        await chat.tap("Log in")
        if elsewhere:
            await chat.tap("‹ mercy")
        gate.set()
        await finish_waiting()
        assert chat.notes() == [] and "AB12-CD34" not in chat.text()
        assert elsewhere or ("○ A newer code took its place." in chat.text() and chat.labels() == ["New code", "‹ mercy"])

    asyncio.run(run())


def test_the_end_of_a_login_is_told_when_telegram_answers_again(two, monkeypatch):
    monkeypatch.setattr(panel, "AGAIN", (0, *[0.05] * 5))
    monkeypatch.setattr(panel, "PAUSE", 0, raising=False)

    async def run():
        gate = asyncio.Event()

        async def waiting():
            await asyncio.wait_for(gate.wait(), 5)
            return {"state": "ok", "user": "octo", "screen": ""}

        two[0].answers |= {"github": "", "github_login": {"code": "AB12-CD34", "screen": ""}, "github_result": lambda code: waiting()}
        chat = Chat()
        await on_pc(chat, "mercy")
        await chat.tap("GitHub")
        await chat.tap("Log in")
        chat.fail = {"edit_message_text": [NetworkError("no network")] * 4, "send_message": [NetworkError("no network")] * 4}
        gate.set()
        await finish_waiting()
        assert "✓ Logged in as octo" in chat.text()

    asyncio.run(run())


@pytest.mark.parametrize("elsewhere", [False, True])
def test_a_good_login_whose_git_setup_failed_is_not_said_to_have_failed_as_a_whole(two, elsewhere):
    async def run():
        gate = asyncio.Event()

        async def waiting():
            await asyncio.wait_for(gate.wait(), 5)
            return {"state": "failed", "user": None, "screen": f"exit status 4\n{github.GIT_NOT_SET}"}

        two[0].answers |= {"github": "", "github_login": {"code": "AB12-CD34", "screen": ""}, "github_result": lambda code: waiting()}
        chat = Chat()
        await on_pc(chat, "mercy")
        await chat.tap("GitHub")
        await chat.tap("Log in")
        if elsewhere:
            await chat.tap("‹ mercy")
        gate.set()
        await finish_waiting()
        said = chat.text(chat.notes()[0]) if elsewhere else chat.text()
        assert "git could not be set up" in said and "did not work" not in said

    asyncio.run(run())


def test_a_pc_without_gh_says_how_to_install_it(two, monkeypatch):
    monkeypatch.setattr(github, "GH", "no-such-gh")

    async def run():
        two[0].answers["github"] = None
        chat = Chat()
        await on_pc(chat, "mercy")
        await chat.tap("GitHub")
        assert "✕ gh is not installed on this PC. At mercy, run:\nsudo apt install gh" in chat.text()
        assert chat.labels() == ["↻ Try again", "Log in", "‹ mercy"]

    asyncio.run(run())


def test_the_wait_for_a_code_counts_for_the_tap_that_asked_and_for_a_start(two):
    async def run():
        held = []
        two[0].answers |= {"github": "", "github_login": {"code": "AB12-CD34", "screen": ""},
                           "github_result": lambda code: asyncio.Event().wait()}     # nobody enters the code
        chat = Chat()
        await on_pc(chat, "mercy")
        await chat.tap("GitHub")
        token = tasks.COUNTING.set(held)
        try:
            await chat.tap("Log in")
            assert len(held) == 1
            held[0].cancel()
            chat.restart()
            await github_ui.wake(SimpleNamespace(bot=chat, chat_data={1: chat.ctx.chat_data}))
            assert len(held) == 2
        finally:
            tasks.COUNTING.reset(token)
            for task in list(panel.TASKS):
                task.cancel()

    asyncio.run(run())


def test_github_that_gives_no_code_or_no_answer(two):
    async def run():
        two[0].answers |= {"github": None, "github_login": {"code": None, "screen": "gh: no network"}}
        chat = Chat()
        await on_pc(chat, "mercy")
        await chat.tap("GitHub")
        assert "✕ GitHub did not answer." in chat.text() and chat.labels() == ["↻ Try again", "Log in", "‹ mercy"]
        await chat.tap("Log in")
        assert "✕ gh printed no code." in chat.text() and "no network" in chat.text()

    asyncio.run(run())
