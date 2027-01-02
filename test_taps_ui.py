"""A tap counts once, not once a page (contracts 26.4): the second tap on a button that does something gives the answer of the first one and
does nothing more, within one second and also after a start of the bot. The buttons that move files are in test_send_*.py."""
import asyncio
from types import SimpleNamespace

import pytest

import github_ui
import panel
from fakechat import OPENED, SESSION, Chat, fill, on_projects
from marks import MARKS
from test_guard import daemon
from test_login_faults import at_code_step
from test_logins import CODE, claude, on_pc


def later(gate: asyncio.Event, answer):
    """An answer of the PC that comes when the test says so."""
    async def wait():
        await asyncio.wait_for(gate.wait(), 5)
        return answer
    return wait()


def starts_again(chat: Chat) -> None:
    """A start of the bot: the marks are in its memory only."""
    chat.restart()
    MARKS.kept.clear()


def test_stop_it_tapped_again_after_the_end_and_after_a_start_of_the_bot(two):
    async def run():
        two[0].answers |= {"running": [SESSION], "session": SESSION, "stop": None}
        chat = Chat()
        await on_pc(chat, "mercy")
        await chat.tap("Sessions")
        await chat.tap("● api")
        await chat.tap("Stop")
        yes = chat.button("Stop it").callback_data
        await chat.press(yes)
        assert "✓ Stopped." in chat.text()
        assert await chat.press(yes) == ["Done already."] and "✓ Stopped." in chat.text()
        starts_again(chat)
        assert await chat.press(yes) == ["That question is old. Here it is again."] and "Stop this session?" in chat.text()
        assert two[0].did("stop") == [{"names": ["rc-api"]}]

    asyncio.run(run())


def test_stop_them_tapped_twice_and_after_a_start_of_the_bot(two):
    async def run():
        gate = asyncio.Event()
        claude(two[0])
        two[0].answers["stop_older"] = lambda before: later(gate, 2)
        chat = Chat()
        await at_code_step(chat)
        await chat.type(CODE)
        await chat.tap("Stop those 2 sessions")
        yes = chat.button("Stop them").callback_data
        first = asyncio.create_task(chat.press(yes))
        await chat.until(lambda: two[0].did("stop_older") != [])
        second = asyncio.create_task(chat.press(yes))
        await chat.until(lambda: "Already stopping them." in chat.toasts)
        gate.set()
        await asyncio.gather(first, second)
        assert "✓ Stopped 2 sessions" in chat.text() and chat.notes() == []
        assert await chat.press(yes) == ["Done already."]
        starts_again(chat)
        assert await chat.press(yes) == ["That question is old. Here it is again."] and "Stop them" in chat.labels()
        assert two[0].did("stop_older") == [{"before": 1760000000}]

    asyncio.run(run())


def test_log_in_to_github_tapped_twice_and_after_a_start_of_the_bot_gives_one_code(two):
    async def run():
        gate, never = asyncio.Event(), asyncio.Event()
        two[0].answers |= {"github": "", "github_login": lambda: later(gate, {"code": "AB12-CD34", "screen": ""}),
                           "github_result": lambda code: later(never, {})}
        chat = Chat()
        await on_pc(chat, "mercy")
        await chat.tap("GitHub")
        data = chat.button("Log in").callback_data
        first = asyncio.create_task(chat.press(data))
        await chat.until(lambda: two[0].did("github_login") != [])
        second = asyncio.create_task(chat.press(data))
        await asyncio.sleep(0.05)
        gate.set()
        await asyncio.gather(first, second)
        await chat.press(data)                                  # one more, behind them
        assert "AB12-CD34" in chat.text() and len(two[0].did("github_login")) == 1 and len(panel.TASKS) == 1
        for task in list(panel.TASKS):                          # the bot stops and starts again
            task.cancel()
        chat.restart()
        await github_ui.wake(SimpleNamespace(bot=chat, chat_data={1: chat.ctx.chat_data}))
        await chat.press(data)
        assert "AB12-CD34" in chat.text() and len(two[0].did("github_login")) == 1
        for task in list(panel.TASKS):
            task.cancel()

    asyncio.run(run())


def test_a_chat_tapped_twice_is_resumed_once(two):
    async def run():
        gate = asyncio.Event()
        fill(two[0], open_chat=lambda path, chat: later(gate, OPENED))
        chat = Chat()
        await on_projects(chat)
        await chat.tap("api")
        await chat.tap("Resume a chat")
        data = chat.button("chat 0").callback_data
        first = asyncio.create_task(chat.press(data))
        await chat.until(lambda: two[0].did("open_chat") != [])
        second = asyncio.create_task(chat.press(data))
        await asyncio.sleep(0.05)
        gate.set()
        await asyncio.gather(first, second)
        assert len(two[0].did("open_chat")) == 1 and "Resumed" in chat.text() and chat.notes() == []

    asyncio.run(run())


def test_switch_account_and_the_email_tapped_twice_begin_one_login(two):
    async def run():
        gate = asyncio.Event()
        claude(two[0])
        two[0].answers["login"] = lambda email: later(gate, {"url": "https://claude.com/x?state=first", "screen": ""})
        chat = Chat()
        await on_pc(chat, "mercy")
        await chat.tap("Claude login")
        data = chat.button("Switch account").callback_data
        await chat.press(data)
        await chat.press(data)
        first = asyncio.create_task(chat.type("new@example.com"))
        await chat.until(lambda: two[0].did("login") != [])
        second = asyncio.create_task(chat.type("new@example.com"))
        await asyncio.sleep(0.05)
        gate.set()
        await asyncio.gather(first, second)
        assert len(two[0].did("login")) == 1 and chat.button("Open the sign-in page")

    asyncio.run(run())


@pytest.mark.parametrize("label, path", [("Lock", "/api/lock"), ("Unlock", "/api/unlock")])
def test_lock_and_unlock_tapped_twice_do_no_more_than_once(two, monkeypatch, label, path):
    """Locking what is locked (and unlocking what is open) changes nothing, so both taps may reach Face Guard."""
    calls = daemon(monkeypatch)

    async def run():
        chat = Chat()
        await chat.command("/guard")
        await chat.tap(label)
        await chat.tap(label)
        assert [call for call in calls if call[0] == "POST"] == [("POST", path)] * 2 and f"✓ {label} sent." in chat.text()
        assert len(chat.bot_messages()) == 1

    asyncio.run(run())
