"""Claude sessions when something is not as it should be: tmux stuck, refusing or missing, a window that he has split, a folder that
has gone, two sides at once. Real tmux on the test's own socket (conftest.py)."""
import asyncio
import os
import signal
import subprocess
import time
from pathlib import Path

import pytest

import login_pane
import sessions

URL_CMD = ["sh", "-c", "echo 'Open: https://claude.ai/code/session_TEST.'; sleep 60"]


def tmux(*args: str) -> str:
    return subprocess.run(["tmux", "-L", sessions.SOCKET, *args], capture_output=True, text=True, timeout=10).stdout.strip()


def test_a_tmux_that_hangs_does_not_hold_the_bot(tmp_path: Path, monkeypatch):
    async def run():
        await sessions.start(tmp_path, URL_CMD)
        monkeypatch.setattr(sessions, "TMUX_WAIT", 1, raising=False)
        server = int(tmux("display-message", "-p", "#{pid}"))
        os.kill(server, signal.SIGSTOP)
        try:
            began = time.monotonic()
            with pytest.raises(RuntimeError, match="does not answer"):
                await asyncio.wait_for(sessions.list_sessions(), 8)
            assert time.monotonic() - began < 5
        finally:
            os.kill(server, signal.SIGCONT)
        assert len(await sessions.list_sessions()) == 1

    asyncio.run(run())


def said_by_tmux(tmp_path: Path, monkeypatch, patched, line: str) -> None:
    (tmp_path / "bin").mkdir()
    (tmp_path / "bin" / "tmux").write_text(f"#!/bin/sh\necho '{line}' >&2\nexit 1\n")
    (tmp_path / "bin" / "tmux").chmod(0o755)
    patched.setenv("PATH", f"{tmp_path}/bin:/usr/bin:/bin")


@pytest.mark.parametrize("line", ["protocol version mismatch (client 8, server 7)", "error connecting to /tmp/x (Permission denied)"])
def test_a_tmux_that_refuses_is_said_and_not_shown_as_no_sessions(tmp_path: Path, monkeypatch, line):
    with monkeypatch.context() as patched:           # off again before the test's own tmux server is ended
        said_by_tmux(tmp_path, monkeypatch, patched, line)
        with pytest.raises(RuntimeError, match=line.split(" (")[0]):
            asyncio.run(sessions.list_sessions())


def test_the_count_of_sessions_is_none_when_tmux_refuses(tmp_path: Path, monkeypatch):
    """For the card and page of the PC: they stay, without the number."""
    with monkeypatch.context() as patched:
        said_by_tmux(tmp_path, monkeypatch, patched, "error connecting to /tmp/x (Permission denied)")
        assert asyncio.run(sessions.running()) is None

    async def run():
        await sessions.start(tmp_path, ["sleep", "60"])
        assert await sessions.running() == 1

    asyncio.run(run())


def test_the_last_session_has_just_ended_and_its_server_has_not():
    """What a look says that falls between the two; `exit-empty off` in his ~/.tmux.conf makes it last."""
    async def run():
        await sessions._tmux("new-session", "-d", "-s", "rc-api", "sleep 60", ";", "set-option", "-g", "exit-empty", "off")
        await sessions._tmux("kill-session", "-t", "=rc-api")
        assert (await sessions._tmux("list-panes", "-a"))[0] == 1
        assert await sessions.list_sessions() == []

    asyncio.run(run())


@pytest.mark.parametrize("begins", ["a session", "a login"])
def test_a_server_that_is_just_going_does_not_refuse_what_is_begun_anew(tmp_path: Path, monkeypatch, begins):
    """The last session of a server was replaced: 1 of 640 times under load, tmux said this to the new one."""
    real, asked = sessions._tmux, []

    async def going(*args):
        asked.append(args[0])
        return (1, "server exited unexpectedly\n") if asked.count("new-session") == 1 and args[0] == "new-session" else await real(*args)

    async def run():
        monkeypatch.setattr(sessions, "_tmux", going)
        if begins == "a session":
            await sessions.start(tmp_path, URL_CMD)
            assert not (await sessions.find(tmp_path)).dead
        else:
            await login_pane.begin("auth-login", "sleep 60")
            assert await login_pane.outcome("auth-login") is None
        assert asked.count("new-session") == 2

    asyncio.run(run())


@pytest.mark.parametrize("line", ["no server running on /tmp/x", "error connecting to /tmp/x (No such file or directory)",
                                  "server exited unexpectedly", "no sessions"])
def test_no_server_means_no_sessions(tmp_path: Path, monkeypatch, line):
    with monkeypatch.context() as patched:
        said_by_tmux(tmp_path, monkeypatch, patched, line)
        assert asyncio.run(sessions.list_sessions()) == []


def test_a_pc_without_tmux(tmp_path: Path, monkeypatch):
    async def run():
        assert await sessions.list_sessions() == []
        with pytest.raises(RuntimeError, match="tmux is not installed"):
            await sessions.start(tmp_path, URL_CMD)

    with monkeypatch.context() as patched:
        patched.setenv("PATH", str(tmp_path))
        asyncio.run(run())


def test_a_folder_that_has_gone_starts_nothing(tmp_path: Path):
    """tmux would start it in the home folder, under the name of the project."""
    async def run():
        with pytest.raises(RuntimeError, match="not there"):
            await sessions.start(tmp_path / "gone", URL_CMD)
        assert await sessions.list_sessions() == []

    asyncio.run(run())


def test_a_folder_whose_name_is_not_utf_8_is_refused_with_a_word(tmp_path: Path):
    """claude 2.1.358 answers there that the folder does not exist. Each tap left a session that no list could match to the folder."""
    folder = Path(os.fsdecode(os.fsencode(tmp_path) + b"/caf\xe9"))
    folder.mkdir()
    config = tmp_path / ".claude.json"

    async def run():
        with pytest.raises(RuntimeError, match="its name is not UTF-8"):
            await sessions.start(folder, URL_CMD)
        with pytest.raises(RuntimeError, match="its name is not UTF-8") as error:
            sessions.trust(folder, config)
        str(error.value).encode()                               # it goes into a message
        assert await sessions.list_sessions() == [] and not config.exists()

    asyncio.run(run())


def test_a_session_that_is_being_stopped_is_not_handed_out_as_running(tmp_path: Path):
    async def run():
        s = await sessions.start(tmp_path, URL_CMD)
        tmux("set-option", "-t", f"={s.name}:", "@stopping", str(int(time.time())))
        with pytest.raises(RuntimeError, match="being stopped"):
            await sessions.start(tmp_path, URL_CMD)

    asyncio.run(run())


def test_a_clock_that_went_back_does_not_leave_a_session_stopping(tmp_path: Path):
    """A stop died in the middle and the clock was set back after it: the mark lies in the future then."""
    async def run():
        s = await sessions.start(tmp_path, URL_CMD)
        tmux("set-option", "-t", f"={s.name}:", "@stopping", str(int(time.time()) + 3600))
        assert not (await sessions.find(tmp_path)).stopping
        assert (await sessions.start(tmp_path, URL_CMD)).name == s.name

    asyncio.run(run())


def claude_that_ends_cleanly(done: Path) -> list[str]:
    return ["sh", "-c", f"trap 'touch \"{done}\"; exit 0' INT; echo https://claude.ai/code/x; while :; do sleep 0.1; done"]


def test_stop_reaches_claude_when_he_has_split_the_window(tmp_path: Path, monkeypatch):
    """He may attach and split: the new pane is the active one then, and Ctrl-C must still go to claude."""
    monkeypatch.setattr(sessions, "GRACE", 3.0)
    done = tmp_path / "ended-cleanly"

    async def run():
        s = await sessions.start(tmp_path, claude_that_ends_cleanly(done))
        assert await sessions.wait_for_url(s.name, 10)
        tmux("split-window", "-t", f"={s.name}:", "sleep", "60")
        await sessions.stop(s.name)
        assert done.exists() and await sessions.list_sessions() == []

    asyncio.run(run())


def test_a_session_with_two_panes_is_one_row(tmp_path: Path):
    async def run():
        s = await sessions.start(tmp_path, URL_CMD)
        tmux("split-window", "-t", f"={s.name}:", "sleep", "60")
        assert [(x.name, x.dead) for x in await sessions.list_sessions()] == [(s.name, False)]

    asyncio.run(run())


def test_replacing_an_ended_session_ends_none_that_has_just_been_started(tmp_path: Path, monkeypatch):
    """Two taps on an ended session: the second must not take away what the first has started meanwhile."""
    async def run():
        live = await sessions.start(tmp_path, URL_CMD)
        assert await sessions.wait_for_url(live.name, 10)
        before = tmux("display-message", "-p", "-t", f"={live.name}:", "#{pane_pid}")
        answers, real = [sessions.Session(live.name, str(tmp_path), True)], sessions.find

        async def as_it_looked_a_moment_ago(folder):
            return answers.pop() if answers else await real(folder)

        monkeypatch.setattr(sessions, "find", as_it_looked_a_moment_ago)
        again = await sessions.start(tmp_path, URL_CMD)
        assert again.name == live.name
        assert tmux("display-message", "-p", "-t", f"={live.name}:", "#{pane_pid}") == before

    asyncio.run(run())


def test_one_stop_that_fails_does_not_cut_off_the_others(monkeypatch, capsys):
    """At a shutdown every session gets its Ctrl-C, whatever happens to one of them."""
    stopped = []

    async def stop(name):
        if name == "rc-a":
            raise RuntimeError("tmux on this PC does not answer.")
        await asyncio.sleep(0.3)
        stopped.append(name)

    async def listed():
        return [sessions.Session("rc-a", "/a", False), sessions.Session("rc-b", "/b", False)]

    monkeypatch.setattr(sessions, "stop", stop)
    monkeypatch.setattr(sessions, "list_sessions", listed)
    asyncio.run(sessions.stop_all())
    assert stopped == ["rc-b"] and "rc-a" in capsys.readouterr().err
