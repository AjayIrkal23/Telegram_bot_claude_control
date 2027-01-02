"""The actions that look a button up again on its PC, with a real tmux server of the test's own."""
import asyncio
import errno
import io
import json
import sys
import threading
import time
from pathlib import Path

import agent
import pccall
import pcs
import project_folders
import sessions
from pcs import Offline

URL_CMD = ["sh", "-c", "echo 'Open: https://claude.ai/code/session_TEST.'; sleep 60"]


def test_find_looks_a_folder_up_by_its_mark(tmp_path: Path, monkeypatch):
    monkeypatch.setenv("PROJECTS_ROOT", str(tmp_path))
    (tmp_path / "My App").mkdir()

    async def run():
        found = await agent.find(agent.mark("My App"))
        assert found == {"path": str(tmp_path / "My App"), "label": "My App", "session": None}
        assert (await agent.find("~"))["label"] == "Home folder"
        assert await agent.find(agent.mark("Another")) is None and await agent.find("../../etc") is None
        await sessions.start(tmp_path / "My App", URL_CMD)
        await sessions.wait_for_url("rc-My_App", 10)
        live = (await agent.find(agent.mark("My App")))["session"]
        assert live["name"] == "rc-My_App" and live["url"] == "https://claude.ai/code/session_TEST" and not live["dead"]
        assert "Open: https://claude.ai/code/session_TEST." in live["tail"] and time.time() - live["since"] < 30
        assert await agent.session(agent.mark("rc-My_App")) == live
        assert await agent.session(agent.mark("rc-nothing")) is None
        assert [s["label"] for s in await agent.running()] == ["My App"]

    asyncio.run(run())


def test_two_folders_of_projects_with_the_same_name_keep_their_projects_apart(tmp_path: Path, monkeypatch):
    first, one, other = tmp_path / "code", tmp_path / "a" / "work", tmp_path / "b" / "work"
    for root in (first, one, other):
        (root / "api").mkdir(parents=True)
    monkeypatch.setenv("PROJECTS_ROOT", f"{first}:{one}:{other}")

    async def run():
        names = (await agent.projects())["names"]
        assert names == ["api", "a/work/api", "b/work/api"] and len({agent.mark(n) for n in names}) == 3
        seen = await agent.find(agent.mark("b/work/api"))                       # the folder that he saw on the button
        assert seen["path"] == str(other / "api") and seen["label"] == "b/work/api"
        assert (await agent.find(agent.mark("a/work/api")))["path"] == str(one / "api")
        assert (await agent.find(agent.mark("api")))["label"] == "api"
        assert await agent.folder("work/api") is None                           # a name that says not which one

    asyncio.run(run())


def test_the_link_of_a_resumed_chat_is_the_one_of_its_status_line(tmp_path: Path):
    """A resumed chat redraws its history, which may quote old links: only the status line counts."""
    tui = ["sh", "-c", "echo 'you: see https://claude.ai/code/session_OLD'; "
                       "echo '/remote-control is active · Continue here, or at https://claude.ai/code/session_LIVE'; "
                       "echo 'and again https://claude.ai/code/session_QUOTED'; sleep 60"]

    async def run():
        s = await sessions.start(tmp_path, tui, interactive=True)
        await sessions.wait_for_url(s.name, 10, sessions.RC_URL_RE)
        assert (await agent.session(agent.mark(s.name)))["url"] == "https://claude.ai/code/session_LIVE"

    asyncio.run(run())


def test_a_resumed_chat_that_is_asked_for_as_a_new_session_gives_no_old_link(tmp_path: Path, monkeypatch):
    """Its link is late, and he taps the folder again: that tap knows no chat, and must not take what the old conversation quotes."""
    monkeypatch.setattr(sessions, "trust", lambda folder: None)     # never his own ~/.claude.json
    online = tmp_path / "online"
    tui = ["sh", "-c", f"echo 'you: see https://claude.ai/code/session_OLD'; while [ ! -e '{online}' ]; do sleep 0.05; done; "
                       "echo '/remote-control is active · Continue here, or at https://claude.ai/code/session_LIVE'; sleep 60"]

    async def run():
        s = await sessions.start(tmp_path, tui, interactive=True)
        while "session_OLD" not in await sessions.output(s.name):
            await asyncio.sleep(0.05)
        asked = asyncio.create_task(agent.open_chat(str(tmp_path)))
        await asyncio.wait({asked}, timeout=1)
        online.touch()
        got = await asked
        assert got["url"] == "https://claude.ai/code/session_LIVE" and got["reused"]

    asyncio.run(run())


def test_a_disk_that_does_not_answer_holds_neither_the_bot_nor_the_page(tmp_path: Path, monkeypatch):
    """A projects folder on a network disk that has gone: the look at it never ends, and the page says so."""
    gone = threading.Event()
    monkeypatch.setattr(pccall, "MORE", 0)
    monkeypatch.setenv("PROJECTS_ROOT", str(tmp_path))
    monkeypatch.setattr(project_folders, "list_projects", lambda root: gone.wait(20) and [])
    monkeypatch.setattr(project_folders, "resolve_project", lambda root, name: gone.wait(20) and root)

    async def run():
        beats = 0
        try:
            for op, args in (("projects", {}), ("folder", {"name": "api"})):
                asked = asyncio.create_task(pccall.call(pcs.PCS.me, op, 0.2, **args))
                while not asked.done():
                    beats += 1
                    await asyncio.sleep(0.01)
                assert isinstance(asked.exception(), Offline), op
        finally:
            gone.set()
        assert beats > 10                       # the other taps went on meanwhile

    asyncio.run(run())


def test_a_folder_of_projects_that_cannot_be_read_is_said_in_words(tmp_path: Path, monkeypatch, capsys):
    """A network disk that fails: the sentence and the folder go to the page, the system's words with their number to the log."""
    def broken(root):
        raise OSError(errno.EIO, "Input/output error", str(root))

    monkeypatch.setenv("PROJECTS_ROOT", str(tmp_path))
    monkeypatch.setenv("PC_NAME", "mercy")
    monkeypatch.setattr(agent, "read_env", lambda file: None)
    monkeypatch.setattr(project_folders, "list_projects", broken)
    monkeypatch.setattr(sys, "stdin", io.StringIO('{"op": "projects", "args": {}}'))
    agent.main()
    answer = json.loads(capsys.readouterr().out)
    assert answer["error"] == "mercy could not read the folders of your projects."
    assert answer["folder"] == str(tmp_path) and "Errno 5" in answer["log"]


def test_stop_older_stops_only_what_ran_before(tmp_path: Path, monkeypatch):
    monkeypatch.setattr(sessions, "GRACE", 2.0)
    old, new = tmp_path / "old", tmp_path / "new"
    old.mkdir(), new.mkdir()

    async def run():
        await sessions.start(old, URL_CMD)
        switched = int(time.time())                          # the account changes here
        await asyncio.sleep(1.1)
        await sessions.start(new, URL_CMD)
        assert await agent.stop_older(switched) == 1
        assert [s.folder for s in await sessions.list_sessions()] == [str(new)]
        assert await agent.stop_older(switched) == 0

    asyncio.run(run())


def test_clear_takes_only_what_has_ended_off_the_list(tmp_path: Path, monkeypatch):
    ended, live = tmp_path / "ended", tmp_path / "live"
    ended.mkdir(), live.mkdir()

    async def run():
        await sessions.start(ended, ["sh", "-c", "exit 1"])
        await sessions.start(live, URL_CMD)
        while not (await sessions.find(ended)).dead:
            await asyncio.sleep(0.05)
        await agent.OPS["clear"](names=["rc-live"])
        assert len(await sessions.list_sessions()) == 2
        await agent.OPS["clear"](names=["rc-ended", "rc-live", "rc-nothing"])
        assert await sessions.list_sessions() == [sessions.Session("rc-live", str(live), False)]

        # started anew right after the look at the list, and a row that a folder name with a line break has forged
        async def before():
            return [sessions.Session(name, str(live), True) for name in ("rc-live", "rc-live' ; kill-server ; '")]
        with monkeypatch.context() as only_here:             # never monkeypatch.undo(): it would bring back the real tmux socket
            only_here.setattr(sessions, "list_sessions", before)
            await agent.OPS["clear"](names=["rc-live", "rc-live' ; kill-server ; '"])
        assert [s.name for s in await sessions.list_sessions()] == ["rc-live"]

    asyncio.run(run())


def test_the_actions_of_the_pages_are_in_the_list():
    assert {"find", "session", "stop_older", "clear"} <= set(agent.OPS)
