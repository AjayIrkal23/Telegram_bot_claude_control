"""A restart of the bot while a GitHub code is on the page: somebody waits for it again (`github_ui.wake`)."""
import asyncio

import github_ui
import panel
from fakechat import Chat
from fakefiles import app_of

CODE = {"code": "AB12-CD34", "screen": ""}
IN = {"state": "ok", "user": "octo", "screen": ""}


def end(state: str) -> dict:
    return {"state": state, "user": None, "screen": ""}


async def stopped() -> None:
    """The bot stops: nothing waits any more."""
    tasks = list(panel.TASKS)
    for task in tasks:
        task.cancel()
    await asyncio.gather(*tasks, return_exceptions=True)


async def woken(chat: Chat) -> None:
    await github_ui.wake(app_of(chat))
    await asyncio.wait_for(asyncio.gather(*panel.TASKS), 5)


class Login:
    """A code that nobody has entered until `say` is given."""

    def __init__(self, pc):
        self.say, self.asked = None, 0
        pc.answers |= {"github": "", "github_login": CODE, "github_result": lambda code: self.result()}

    async def result(self) -> dict:
        self.asked += 1
        await asyncio.sleep(0.01)
        return self.say or end("pending")


async def on_code_page(chat: Chat, login: Login) -> None:
    await chat.command("/start")
    await chat.tap("mercy")
    await chat.tap("GitHub")
    await chat.tap("Log in")
    await chat.until(lambda: login.asked)


def test_the_page_still_changes_after_a_restart(two):
    async def run():
        chat, login = Chat(), Login(two[0])
        await on_code_page(chat, login)
        await stopped()
        login.say = IN
        await woken(chat)
        assert "✓ Logged in as octo" in chat.text() and chat.labels() == ["‹ mercy"] and len(chat.bot_messages()) == 1
        assert two[0].did("github_result")[-1] == {"code": "AB12-CD34"}

    asyncio.run(run())


def test_what_has_been_told_is_not_told_after_the_next_start(two):
    async def run():
        chat, login = Chat(), Login(two[0])
        await on_code_page(chat, login)
        login.say = IN
        await asyncio.gather(*panel.TASKS)
        asked = login.asked
        await woken(chat)
        assert login.asked == asked and chat.notes() == []

    asyncio.run(run())


def test_an_end_on_a_page_that_he_had_left_comes_beside_the_panel(two):
    async def run():
        chat, login = Chat(), Login(two[0])
        await on_code_page(chat, login)
        await chat.tap("‹ mercy")
        seen = login.asked
        await chat.until(lambda: login.asked > seen + 2)      # the waiting has noticed
        await stopped()
        login.say = IN
        await woken(chat)
        note, = chat.notes()
        assert chat.text(note) == "✓ mercy is logged in to GitHub as octo." and "Sessions" in chat.text()

    asyncio.run(run())


def test_a_code_entered_while_the_bot_was_down_is_not_said_to_have_run_out(two, monkeypatch):
    monkeypatch.setattr(github_ui, "VALID", 0.05)

    async def run():
        chat, login = Chat(), Login(two[0])
        await on_code_page(chat, login)
        await stopped()
        await asyncio.sleep(0.1)
        login.say = IN
        await woken(chat)
        assert "✓ Logged in as octo" in chat.text() and "ran out" not in chat.text()

    asyncio.run(run())


def test_a_code_that_ran_out_while_the_bot_was_down_is_said_so(two, monkeypatch):
    """gh has been ended by its time limit meanwhile: that is not a login that did not work."""
    monkeypatch.setattr(github_ui, "VALID", 0.05)

    async def run():
        chat, login = Chat(), Login(two[0])
        await on_code_page(chat, login)
        await stopped()
        await asyncio.sleep(0.1)
        login.say = end("failed")
        await woken(chat)
        assert "○ The code ran out before it was entered." in chat.text() and chat.labels() == ["New code", "‹ mercy"]

    asyncio.run(run())


def test_after_a_restart_of_the_pc_the_page_says_what_holds(two):
    """The pane of the login is gone with the PC: no newer code has taken its place."""
    async def run():
        chat, login = Chat(), Login(two[0])
        await on_code_page(chat, login)
        await stopped()
        login.say = end("gone")
        await woken(chat)
        assert "○ Not logged in to GitHub." in chat.text() and "newer" not in chat.text() and chat.notes() == []
        assert chat.labels() == ["Log in", "‹ mercy"]

    asyncio.run(run())


def test_a_newer_code_is_the_one_that_is_waited_for(two):
    async def run():
        chat, login, replaced = Chat(), Login(two[0]), asyncio.Event()

        async def older():
            await replaced.wait()
            return end("gone")

        await on_code_page(chat, login)
        two[0].answers |= {"github_login": {"code": "EF56-GH78", "screen": ""},
                           "github_result": lambda code: older() if code == "AB12-CD34" else login.result()}
        await chat.tap("‹ mercy")
        await chat.tap("GitHub")
        await chat.tap("Log in")
        replaced.set()                                        # the older one ends after the newer code has been kept
        seen = login.asked
        await chat.until(lambda: login.asked > seen + 2)
        assert "EF56-GH78" in chat.text()                     # of the two codes, the one on his screen stays
        await stopped()
        two[0].calls.clear()
        login.say = IN
        await woken(chat)
        assert two[0].did("github_result") == [{"code": "EF56-GH78"}] and "✓ Logged in as octo" in chat.text()

    asyncio.run(run())


def test_a_damaged_file_or_a_pc_that_is_not_ours_any_more_does_not_stop_the_start(two):
    async def run():
        chat = Chat()
        kept = panel.STATE.with_name("claude-rc-bot.github.json")
        for junk in ("{", "[]", '{"a": 5, "b": {"chat": "1"}}',
                     '{"1:old": {"chat": 1, "pc": "old", "code": "X", "until": 0, "here": true}}'):
            kept.write_text(junk)
            await woken(chat)
        assert kept.read_text() == "{}" and chat.bot_messages() == []

    asyncio.run(run())


def test_the_kept_code_is_for_his_eyes_only(two):
    async def run():
        chat, login = Chat(), Login(two[0])
        await on_code_page(chat, login)
        assert panel.STATE.with_name("claude-rc-bot.github.json").stat().st_mode & 0o077 == 0
        await stopped()

    asyncio.run(run())
