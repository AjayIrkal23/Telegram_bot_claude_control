"""The Claude login from the chat: email, code, how it ends, the sessions of the old account."""
import asyncio
from pathlib import Path

import account
import agent
import sessions
from fakechat import Chat

LINK = "https://claude.com/cai/oauth/authorize?x=1&state=first"
CODE = "good_code_0123456789#state"


def claude(pc, result: str = "ok", running=("rc-a", "rc-b")) -> None:
    pc.answers |= {"login": {"url": LINK, "screen": ""}, "whoami": "old@example.com (Max)", "stop_older": len(running),
                   "login_code": lambda code, seen: {"result": result, "running": list(running), "at": 1760000000,
                                                     "screen": f"Paste code here if prompted > {code}\nEmail: new@example.com"},
                   "projects": {"root": "/r", "names": ["alpha"]}}


async def on_pc(chat: Chat, name: str) -> None:
    await chat.command("/start")
    await chat.tap(name)


def test_a_claude_account_switch_inside_the_panel(two):
    async def run():
        two[1].here = True                                  # the bot works on the PC that it runs on
        claude(two[1])
        chat = Chat()
        await on_pc(chat, "girni")
        assert chat.labels()[:2] == ["Log in to Claude", "Log in to GitHub"]      # nothing logged in there yet
        assert chat.button("Log in to Claude").api_kwargs == {"style": "primary"}
        await chat.tap("Log in to Claude")
        assert "Type the account's email." in chat.text() and chat.labels() == ["Cancel"]
        await chat.type("hello there")
        assert "✕ That is not an email address." in chat.text() and two[1].did("login") == []
        await chat.type("new@example.com")
        assert two[1].did("login") == [{"email": "new@example.com"}] and chat.button("Open the sign-in page").url == LINK
        await chat.type("12 34")
        assert "✕ That is not the code" in chat.text() and two[1].did("login_code") == []
        await chat.type(CODE)
        assert two[1].did("login_code") == [{"code": CODE, "seen": "first"}] and "✓ Logged in." in chat.text()
        assert "Email: new@example.com" in chat.text() and "good_code" not in chat.text()
        assert "2 running sessions still use the old account." in chat.text()
        assert chat.his_messages() == [] and len(chat.bot_messages()) == 1          # nothing he typed is left in the chat
        await chat.tap("Stop those 2 sessions")
        assert two[1].did("stop_older") == []                                       # a second tap for what ends chats
        await chat.tap("Stop them")
        assert two[1].did("stop_older") == [{"before": 1760000000}] and "✓ Stopped 2 sessions" in chat.text()
        assert two[0].did("login") == []

    asyncio.run(run())


def test_the_switch_through_the_real_pc_stops_the_sessions_of_the_old_account(mine, tmp_path: Path, monkeypatch):
    """Down to the actions of the PC: only claude, the account file and GitHub are stood in for; tmux is real."""
    pasted = []

    async def start(email):
        return LINK

    async def submit(code, seen=None):
        pasted.append((code, seen))
        return "ok"

    async def screen(lines=12):
        return "Email: new@example.com"

    async def octo(timeout=5.0):
        return "octo"

    monkeypatch.setattr(account, "start", start)
    monkeypatch.setattr(account, "submit", submit)
    monkeypatch.setattr(account, "screen", screen)
    monkeypatch.setattr(account, "current", lambda: "old@example.com (Max)")
    monkeypatch.setattr(agent.gh, "user", octo)
    monkeypatch.setattr(sessions, "GRACE", 2.0)

    async def run():
        await sessions.start(tmp_path, ["sleep", "60"])
        chat = Chat()
        await on_pc(chat, mine.name)
        await chat.tap("Claude login")
        await chat.tap("Switch account")
        await chat.type("new@example.com")
        await chat.type(CODE)
        assert pasted == [(CODE, "first")] and "1 running session still uses the old account." in chat.text()
        await chat.tap("Stop that session")
        await chat.tap("Stop them")
        assert "✓ Stopped 1 session of the old account." in chat.text() and await sessions.list_sessions() == []

    asyncio.run(run())


def test_the_account_page_and_leaving_a_login_half_done(two):
    async def run():
        claude(two[0])
        chat = Chat()
        await on_pc(chat, "mercy")
        await chat.tap("Claude login")
        assert "● Logged in (Max)\nold@example.com" in chat.text() and chat.labels() == ["Switch account", "‹ mercy"]
        await chat.tap("Switch account")
        await chat.tap("Cancel")
        assert "● Logged in (Max)\nold@example.com" in chat.text()
        await chat.type("alpha@example.com")                                        # no login waits any more: a search
        assert two[0].did("login") == [] and "No folder matches" in chat.text()

    asyncio.run(run())


def test_a_waiting_login_survives_a_restart_of_the_bot(two):
    async def run():
        claude(two[0], running=())
        chat = Chat()
        await on_pc(chat, "mercy")
        await chat.tap("Claude login")
        await chat.tap("Switch account")
        await chat.type("new@example.com")
        chat.restart()
        await chat.type(CODE)
        assert two[0].did("login_code") == [{"code": CODE, "seen": "first"}] and "✓ Logged in." in chat.text()
        assert "old account" not in chat.text() and chat.labels() == ["‹ mercy"]
        chat.ctx.chat_data["panel"].login = ["code", "mercy", "new@example.com"]                     # saved by the bot of before
        await chat.type(CODE)
        assert two[0].did("login_code")[1:] == [{"code": CODE, "seen": None}] and "✓ Logged in." in chat.text()

    asyncio.run(run())


def test_every_end_of_a_claude_login(two):
    async def run():
        chat = Chat()
        for result, says, buttons in (("failed", "✕ Login failed. Nothing was changed.", ["Start again", "‹ mercy"]),
                                      ("gone", "○ This login is over: it has ended, or a newer one took its place.", ["Start again", "‹ mercy"]),
                                      ("pending", "◐ Claude is still busy with it.", ["Cancel"])):
            claude(two[0], result=result)
            await on_pc(chat, "mercy")
            await chat.tap("Claude login")
            await chat.tap("Switch account")
            await chat.type("new@example.com")
            await chat.type(CODE)
            assert says in chat.text() and chat.labels() == buttons and "good_code" not in chat.text()
        two[0].answers["login"] = {"url": None, "screen": "Error: the network is down"}
        await on_pc(chat, "mercy")
        await chat.tap("Claude login")
        await chat.tap("Switch account")
        await chat.type("new@example.com")
        assert "✕ Claude printed no sign-in link." in chat.text() and "the network is down" in chat.text()
        for said in ("timeout: failed to run command ‘claude’: No such file or directory", "zsh:1: command not found: claude"):
            two[0].answers["login"] = {"url": None, "screen": said}
            await chat.tap("Try again")
            await chat.type("new@example.com")
            assert "✕ claude is not installed on this PC. At mercy, run:\ncurl -fsSL https://claude.ai/install.sh | bash" in chat.text()

    asyncio.run(run())


def test_a_claude_file_that_cannot_be_read_is_not_called_logged_in(two):
    async def run():
        claude(two[0])
        two[0].answers["whoami"] = "unknown (could not read ~/.claude.json)"
        chat = Chat()
        await on_pc(chat, "mercy")
        await chat.tap("Claude login")
        assert "✕ Could not read who is logged in." in chat.text() and "● Logged in" not in chat.text()
        assert chat.labels() == ["↻ Try again", "Log in", "‹ mercy"]

    asyncio.run(run())


def test_a_code_sent_twice_is_checked_once(two):
    async def run():
        gate = asyncio.Event()

        async def checking():
            await asyncio.wait_for(gate.wait(), 5)
            return {"result": "ok", "screen": "", "running": [], "at": 1}

        claude(two[0])
        two[0].answers["login_code"] = lambda code, seen: checking()
        chat = Chat()
        await on_pc(chat, "mercy")
        await chat.tap("Claude login")
        await chat.tap("Switch account")
        await chat.type("new@example.com")
        first = asyncio.create_task(chat.type(CODE))
        await chat.until(lambda: two[0].did("login_code") != [])
        second = asyncio.create_task(chat.type(CODE))
        await asyncio.sleep(0.05)
        gate.set()
        await asyncio.gather(first, second)
        assert len(two[0].did("login_code")) == 1 and "✓ Logged in." in chat.text()

    asyncio.run(run())


def test_a_login_of_a_pc_that_has_left_the_settings_says_so(two):
    async def run():
        claude(two[0])
        chat = Chat()
        await on_pc(chat, "mercy")
        await chat.tap("Claude login")
        await chat.tap("Switch account")
        chat.ctx.chat_data["panel"].login = ["email", "studio"]                     # a PC that was taken off the list since
        await chat.type("new@example.com")
        assert "That PC is not on your list any more." in chat.text() and "Your PCs" in chat.text() and two[0].did("login") == []

    asyncio.run(run())


def test_a_login_that_ends_while_he_is_elsewhere_comes_as_a_note(two):
    async def run():
        gate = asyncio.Event()

        async def checking():
            await asyncio.wait_for(gate.wait(), 5)
            return {"result": "ok", "screen": "", "running": [], "at": 1}

        claude(two[0])
        two[0].answers["login_code"] = lambda code, seen: checking()
        chat = Chat()
        await on_pc(chat, "mercy")
        await chat.tap("Claude login")
        await chat.tap("Switch account")
        await chat.type("new@example.com")
        typing = asyncio.create_task(chat.type(CODE))
        await chat.until(lambda: "◐ Checking the code" in chat.text())
        await chat.tap("‹ mercy")
        gate.set()
        await typing
        note, = chat.notes()
        assert chat.text(note) == "✓ mercy is logged in to Claude." and "Sessions" in chat.text()

    asyncio.run(run())


