"""The actions that look a button up again on its PC, with a real tmux server of the test's own."""
import asyncio
import time
from pathlib import Path

import agent
import sessions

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


def test_the_new_actions_can_be_called_from_the_other_pc():
    assert {"find", "session", "stop_older", "clear"} <= set(agent.OPS)
