"""The Claude login from the chat when something comes in between: another login, a silent Telegram, a PC that goes, odd input."""
import asyncio

import pytest
from telegram.error import NetworkError, TimedOut

import account
import panel
from fakechat import Chat
from test_logins import CODE, claude, on_pc


async def at_code_step(chat: Chat, name: str = "mercy") -> None:
    await on_pc(chat, name)
    await chat.tap("Claude login")
    await chat.tap("Switch account")
    await chat.type("new@example.com")


class Slow:
    """An answer of the PC that comes when the test says so."""

    def __init__(self, pc, op: str, answer):
        self.gate, self.answer = asyncio.Event(), answer
        pc.answers[op] = lambda **args: self()

    async def __call__(self):
        await asyncio.wait_for(self.gate.wait(), 5)
        if isinstance(self.answer, Exception):
            raise self.answer
        return self.answer


ENDED = {"result": "failed", "screen": "", "running": [], "at": 1}


def test_the_end_of_an_old_login_does_not_take_the_step_of_a_new_one(two):
    """He leaves while a code is checked and begins anew: the address he types then is for the new login, not a search."""
    async def run():
        claude(two[0])
        chat, slow = Chat(), Slow(two[0], "login_code", ENDED)
        await at_code_step(chat)
        typing = asyncio.create_task(chat.type(CODE))
        await chat.until(lambda: two[0].did("login_code") != [])
        await chat.tap("‹ mercy")
        await chat.tap("Claude login")
        await chat.tap("Switch account")
        slow.gate.set()
        await typing
        await chat.type("second@example.com")
        assert two[0].did("login")[1:] == [{"email": "second@example.com"}]

    asyncio.run(run())


@pytest.mark.parametrize("trouble", [NetworkError("no network"), TimedOut()])
def test_a_login_that_worked_is_told_when_telegram_answers_again(two, monkeypatch, trouble):
    """Without it the page would say "Checking the code" for good, and the code can be used only once."""
    monkeypatch.setattr(panel, "AGAIN", (0, *[0.05] * 5))
    monkeypatch.setattr(panel, "PAUSE", 0, raising=False)

    async def run():
        claude(two[0], running=())
        chat, slow = Chat(), Slow(two[0], "login_code", {**ENDED, "result": "ok"})
        await at_code_step(chat)
        typing = asyncio.create_task(chat.type(CODE))
        await chat.until(lambda: "◐ Checking the code" in chat.text())
        chat.fail = {"edit_message_text": [trouble] * 4, "send_message": [trouble] * 4}
        slow.gate.set()
        await typing
        await asyncio.gather(*panel.TASKS)
        assert "✓ Logged in." in chat.text()

    asyncio.run(run())


def test_a_code_is_sent_on_though_telegram_does_not_show_the_progress(two, monkeypatch):
    """His message with the code has been removed by then."""
    monkeypatch.setattr(panel, "PAUSE", 0, raising=False)

    async def run():
        claude(two[0], running=())
        chat = Chat()
        await at_code_step(chat)
        chat.fail = {"edit_message_text": [NetworkError("no network")] * 3}
        await chat.type(CODE)
        assert len(two[0].did("login_code")) == 1 and "✓ Logged in." in chat.text()

    asyncio.run(run())


def test_a_pc_that_goes_while_he_is_elsewhere_is_told_beside_the_panel(two):
    async def run():
        claude(two[0])
        chat, slow = Chat(), Slow(two[0], "login_code", RuntimeError("tmux on this PC does not answer."))
        await at_code_step(chat)
        typing = asyncio.create_task(chat.type(CODE))
        await chat.until(lambda: two[0].did("login_code") != [])
        await chat.tap("‹ mercy")
        slow.gate.set()
        await typing
        note, = chat.notes()
        assert "Claude login on mercy" in chat.text(note) and "tmux on this PC does not answer." in chat.text(note)

    asyncio.run(run())


def test_a_word_typed_while_a_code_is_checked_does_not_hide_how_it_ends(two):
    async def run():
        claude(two[0], running=())
        chat, slow = Chat(), Slow(two[0], "login_code", {**ENDED, "result": "ok"})
        await at_code_step(chat)
        typing = asyncio.create_task(chat.type(CODE))
        await chat.until(lambda: two[0].did("login_code") != [])
        word = asyncio.create_task(chat.type("is it done?"))
        await asyncio.sleep(0.05)
        assert "◐ Checking the code" in chat.text()
        slow.gate.set()
        await asyncio.gather(typing, word)
        assert "✓ Logged in." in chat.text() and len(two[0].did("login_code")) == 1 and chat.notes() == []

    asyncio.run(run())


def test_a_login_that_claude_finished_after_it_was_called_busy(two):
    """Claude needed longer than the bot waits, and the page asked him to send the code again. Then the login is over because it worked."""
    async def run():
        claude(two[0], result="pending")
        chat = Chat()
        await at_code_step(chat)
        await chat.type(CODE)
        assert "Send the code again." in chat.text()
        claude(two[0], result="gone")
        two[0].answers["whoami"] = "New@example.com (Max)"
        await chat.type(CODE)
        assert "● Logged in (Max)\nNew@example.com" in chat.text() and "is over" not in chat.text()
        await chat.type("alpha")                                                       # the step is done: a search
        assert "alpha" in chat.labels()

    asyncio.run(run())


@pytest.mark.parametrize("answer, says", [(2, "✓ Stopped 2 sessions of the old account on mercy."),
                                          (RuntimeError("tmux on this PC does not answer."), "✕ Could not stop the old sessions on mercy.")])
def test_stopping_the_old_sessions_ends_while_he_is_elsewhere(two, answer, says):
    async def run():
        claude(two[0])
        chat = Chat()
        await at_code_step(chat)
        await chat.type(CODE)
        slow = Slow(two[0], "stop_older", answer)
        await chat.tap("Stop those 2 sessions")
        stopping = asyncio.create_task(chat.tap("Stop them"))
        await chat.until(lambda: two[0].did("stop_older") != [])
        await chat.tap("‹ mercy")
        slow.gate.set()
        await stopping
        note, = chat.notes()
        assert chat.text(note) == says

    asyncio.run(run())


def test_an_address_that_is_too_long_for_a_page_is_refused_with_a_word(two):
    """Telegram takes no page of more than 4096 characters: he would see nothing at all."""
    async def run():
        claude(two[0])
        chat = Chat()
        await on_pc(chat, "mercy")
        await chat.tap("Claude login")
        await chat.tap("Switch account")
        await chat.type("a" * 4080 + "@example.com")
        assert "✕ That is not an email address." in chat.text() and two[0].did("login") == []

    asyncio.run(run())


def test_a_code_that_no_login_waits_for_is_not_searched_for_and_not_repeated(two):
    async def run():
        claude(two[0])
        chat = Chat()
        await on_pc(chat, "mercy")
        await chat.type(CODE)
        assert "No login is waiting for a code here." in chat.text() and "good_code" not in chat.text() and chat.his_messages() == []
        assert two[0].did("projects") == [] and two[0].did("login_code") == []

    asyncio.run(run())


def test_no_piece_of_the_code_comes_back_from_a_narrow_screen():
    """He may look at the login from a terminal of his own: the screen is as narrow as his then, and breaks the code."""
    code = "FIRSTHALFOFTHECODE_0123456789#state_abcdefghijklmnop"
    screen = f"Paste code here if prompted > {code[:20]}\n{code[20:40]}\n{code[40:]}\nLogin successful."
    assert account.without(screen, code) == "Login successful."
    assert account.without("Email: new@example.com", code) == "Email: new@example.com"


def test_the_page_uses_it(two):
    async def run():
        claude(two[0], running=())
        chat = Chat()
        two[0].answers["login_code"] = lambda code, seen: {**ENDED, "result": "ok", "screen": f"> {code[:14]}\n{code[14:]}\nLogin successful."}
        await at_code_step(chat)
        await chat.type(CODE)
        assert "Login successful." in chat.text() and CODE[:14] not in chat.text() and CODE[14:] not in chat.text()

    asyncio.run(run())
