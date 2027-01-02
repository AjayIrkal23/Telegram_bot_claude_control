"""When this PC stands by (contracts 26.2), or he leaves a page just before a start of the bot: what runs ends in a message of its own and
never on a page that is not its own."""
import asyncio
from types import SimpleNamespace

import pytest

import github_ui
import panel
from fakechat import OPENED, Chat, fill, on_projects
from test_login_faults import at_code_step
from test_logins import CODE, claude, on_pc
from test_taps_ui import later

CODE_1 = {"code": "AB12-CD34", "screen": ""}
DONE = {"state": "ok", "user": "octo", "screen": ""}


def app_of(chat: Chat) -> SimpleNamespace:
    return SimpleNamespace(bot=chat, chat_data={1: chat.ctx.chat_data})


async def ends() -> None:
    await asyncio.gather(*panel.TASKS, return_exceptions=True)


def test_a_start_of_a_session_that_ends_after_this_pc_stands_by(two, monkeypatch):
    async def run():
        gate = asyncio.Event()
        fill(two[0], open_chat=lambda path, chat: later(gate, OPENED))
        chat = Chat()
        await on_projects(chat)
        await chat.tap("api")
        starting = asyncio.create_task(chat.tap("New session"))
        await chat.until(lambda: two[0].did("open_chat") != [])
        panel.left(app_of(chat))
        before = chat.text()
        gate.set()
        await starting
        note, = chat.notes()
        assert chat.text() == before and chat.text(note) == "● api is ready on mercy."

    asyncio.run(run())


@pytest.mark.parametrize("flow", ["claude", "github"])
def test_a_login_that_ends_after_this_pc_stands_by(two, flow):
    async def run():
        gate = asyncio.Event()
        chat = Chat()
        claude(two[0])
        if flow == "claude":
            two[0].answers["login_code"] = lambda code, seen: later(gate, {"result": "ok", "screen": "", "running": [], "at": 1})
            await at_code_step(chat)
            job = asyncio.create_task(chat.type(CODE))
            await chat.until(lambda: two[0].did("login_code") != [])
        else:
            two[0].answers |= {"github": "", "github_login": CODE_1, "github_result": lambda code: later(gate, DONE)}
            await on_pc(chat, "mercy")
            await chat.tap("GitHub")
            await chat.tap("Log in")
            job = asyncio.create_task(ends())
        panel.left(app_of(chat))
        before = chat.text()
        gate.set()
        await job
        note, = chat.notes()
        assert chat.text() == before and f"mercy is logged in to {'Claude' if flow == 'claude' else 'GitHub'}" in chat.text(note)

    asyncio.run(run())


@pytest.mark.parametrize("how", ["tap", "standby"])
def test_leaving_just_before_a_start_of_the_bot_keeps_that_page(two, how):
    """The end of the GitHub login was drawn over the page that he went to, because nothing had noted that he had left.
    standby: he went to another PC, whose bot now draws into this message (contracts 26.2)."""
    async def run():
        never = asyncio.Event()
        two[0].answers |= {"github": "", "github_login": CODE_1, "github_result": lambda code: later(never, {})}
        chat = Chat()
        await on_pc(chat, "mercy")
        await chat.tap("GitHub")
        await chat.tap("Log in")
        await chat.until(lambda: two[0].did("github_result") != [])     # it has looked once, while he was on the code
        if how == "tap":
            await chat.tap("‹ mercy")
        else:
            panel.left(app_of(chat))
        here = chat.text()
        for task in list(panel.TASKS):                          # the bot stops before it has looked where he is
            task.cancel()
        await ends()
        chat.restart()
        two[0].answers["github_result"] = DONE
        await github_ui.wake(app_of(chat))
        await ends()
        note, = chat.notes()
        assert chat.text() == here and "mercy is logged in to GitHub" in chat.text(note)

    asyncio.run(run())
