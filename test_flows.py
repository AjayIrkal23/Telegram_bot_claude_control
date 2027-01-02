"""The folders of a PC: list, new session and resume, what stays with its PC and folder, and the "/" commands."""
import asyncio
import shlex
from pathlib import Path

import agent
import panel
import session_ui
import sessions
from fakechat import OPENED, SESSION, Chat, fill, folder, on_projects


def test_a_project_starts_a_new_session_in_the_panel(two):
    async def run():
        fill(two[0])
        chat = Chat()
        await on_projects(chat)
        assert chat.labels() == ["api", "web", "‹ mercy"] and "2 folders. Type a name to search." in chat.text()
        await chat.tap("api")
        assert chat.labels() == ["New session", "Resume a chat", "‹ Projects"] and "mercy › api" in chat.text()
        await chat.tap("New session")
        assert "● Started." in chat.text() and two[0].did("open_chat") == [{"path": "/r/api", "chat": None}]
        assert chat.button("Open in Claude").url == OPENED["url"]
        assert chat.button("Open in Claude").api_kwargs == {"style": "success"}
        assert chat.labels()[1:] == ["Output", "Stop", "‹ Projects", "↻ Refresh"] and len(chat.bot_messages()) == 1

    asyncio.run(run())


def test_claude_at_home_is_on_the_page_of_the_pc(two):
    async def run():
        fill(two[0])
        chat = Chat()
        await chat.command("/start")
        await chat.tap("mercy")
        await chat.tap("Claude at ~")
        assert "mercy › Home folder" in chat.text() and two[0].did("find") == [{"key": "~"}]
        await chat.tap("New session")
        assert two[0].did("open_chat") == [{"path": "/r/Home folder", "chat": None}]

    asyncio.run(run())


def test_resume_pages_through_past_chats_and_opens_the_tapped_one(two):
    async def run():
        fill(two[0])
        chat = Chat()
        await on_projects(chat)
        await chat.tap("api")
        await chat.tap("Resume a chat")
        assert "Resume which chat? Newest first." in chat.text() and chat.labels()[0].startswith("chat 0 (")
        assert chat.labels()[8:] == ["‹", "1 of 2", "›", "‹ api"]
        assert await chat.tap("1 of 2") == [""]              # the counter does nothing
        await chat.tap("‹")                                  # from the first page the arrow goes round to the last
        assert "2 of 2" in chat.labels()
        await chat.tap("›")
        await chat.tap("›")
        assert chat.labels()[0].startswith("chat 8 (") and "2 of 2" in chat.labels()
        await chat.tap("chat 9")
        assert two[0].did("open_chat") == [{"path": "/r/api", "chat": "id9"}] and "● Resumed “chat 9”." in chat.text()

    asyncio.run(run())


def test_a_folder_without_past_chats_offers_a_new_one(two):
    async def run():
        fill(two[0], chats=[])
        chat = Chat()
        await on_projects(chat)
        await chat.tap("api")
        await chat.tap("Resume a chat")
        assert "No past chats here yet." in chat.text() and chat.labels() == ["New session", "‹ api"]

    asyncio.run(run())


def test_a_button_stays_with_its_pc_and_its_folder_after_a_restart(two):
    async def run():
        fill(two[0])
        fill(two[1], names=("admin", "api", "cvat"))         # both PCs have an "api"
        chat = Chat()
        two[1].here = True                                   # his taps have moved the chat to girni's bot
        await on_projects(chat, "girni")
        data = chat.button("api").callback_data
        await chat.tap("‹ girni")
        await chat.tap("‹ PCs")
        two[0].here = True                                   # from here on he is on mercy
        await chat.tap("mercy")
        chat.restart()                                       # and the bot forgets all it had in memory
        two[0].calls.clear()
        two[1].answers["projects"] = {"root": "/r", "names": ["aaa", "api", "cvat"]}   # the list has moved on
        await chat.press(data)                               # mercy's bot never does girni's request
        assert "girni\n✕ Does not answer." in chat.text() and two[0].calls == [] and two[1].did("open_chat") == []
        two[1].here = True
        await chat.press(data)
        await chat.tap("New session")
        assert two[1].did("open_chat") == [{"path": "/r/api", "chat": None}] and two[0].calls == []
        fill(two[1], names=("cvat",))                        # "api" is gone
        popups = await chat.press(data)
        assert popups == ["That folder is not there any more."] and chat.labels() == ["cvat", "‹ girni"]

    asyncio.run(run())


def test_a_folder_with_a_session_shows_it_instead_of_the_question(two):
    async def run():
        fill(two[0], find=folder("api", SESSION))
        chat = Chat()
        await on_projects(chat)
        await chat.tap("api")
        assert "● Running. Started at " in chat.text()
        assert chat.labels() == ["Open in Claude", "Output", "Stop", "‹ Projects", "↻ Refresh"]
        assert two[0].did("open_chat") == []

    asyncio.run(run())


def test_commands_open_the_pages_of_the_pc_he_is_on(two):
    async def run():
        fill(two[1])
        two[1].answers["running"] = []
        chat = Chat()
        await chat.command("/sessions")                      # no PC yet: which one first
        assert "Your PCs" in chat.text()
        two[1].here = True
        await chat.tap("girni")
        await chat.command("/projects")
        assert "girni › Projects" in chat.text()
        await chat.command("/sessions")
        assert "No session is running." in chat.text() and chat.labels() == ["Projects", "‹ girni", "↻ Refresh"]
        await asyncio.gather(*panel.TASKS)
        assert len(chat.bot_messages()) == 1 and chat.his_messages() == []

    asyncio.run(run())


def test_new_session_end_to_end_through_the_trust_prompt(mine, tmp_path: Path, monkeypatch):
    """The real PC: a folder of PROJECTS_ROOT, a fake claude that asks for trust, its link; then one without a link."""
    async def octo(timeout=5.0):
        return "octo"

    monkeypatch.setattr(agent.gh, "user", octo)                  # the card of the real PC must not ask GitHub
    monkeypatch.setenv("PROJECTS_ROOT", str(tmp_path))
    monkeypatch.setattr(sessions, "trust", lambda folder: None)
    monkeypatch.setattr(sessions, "in_login_shell", lambda cmd: cmd)
    monkeypatch.setenv("CLAUDE_CMD", shlex.join(["sh", "-c", "printf 'Trust %s? [y/N] ' \"$PWD\"; read a; [ \"$a\" = y ] || exit 1; "
                                                 "echo 'Continue at https://claude.ai/code?environment=env_T'; sleep 60"]))
    for name in ("good", "stuck"):
        (tmp_path / name).mkdir()

    async def run():
        chat = Chat()
        await chat.command("/projects")
        await chat.tap(mine.name)
        await chat.tap("Projects")
        await chat.tap("good")
        await chat.tap("New session")
        assert "● Started." in chat.text() and "env_T" in chat.button("Open in Claude").url
        monkeypatch.setenv("CLAUDE_CMD", shlex.join(["sh", "-c", "echo 'Connecting… stuck here'; sleep 60"]))
        monkeypatch.setattr(agent, "URL_WAIT", 1)
        monkeypatch.setattr(session_ui, "URL_WAIT", 1)
        await chat.tap("‹ Projects")
        await chat.tap("stuck")
        await chat.tap("New session")
        assert "no link after 1 s" in chat.text() and "stuck here" in chat.text()
        await chat.tap("‹ Projects")
        await chat.tap("good")                               # it runs: its page, with the link from its screen
        assert "● Running." in chat.text() and "env_T" in chat.button("Open in Claude").url

    asyncio.run(run())
