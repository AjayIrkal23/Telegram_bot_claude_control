"""Folder listing/validation + real tmux session lifecycle (a fake command stands in for claude). conftest.py gives every
test a tmux server of its own. What claude shows and asks: test_claude_code.py; what goes wrong: test_trouble.py."""
import asyncio
import os
import shutil
import subprocess
from pathlib import Path

import pytest

import sessions
from projects import list_projects, resolve_project

URL_CMD = ["sh", "-c", "echo 'Open: https://claude.ai/code/session_TEST.'; sleep 60"]


def test_list_and_resolve(tmp_path: Path):
    for n in ("beta", "Alpha", ".hidden", "gamma dir"):
        (tmp_path / n).mkdir()
    (tmp_path / "file.txt").write_text("x")
    (tmp_path / "escape").symlink_to(tmp_path.parent)
    assert list_projects(tmp_path) == ["Alpha", "beta", "escape", "gamma dir"]
    assert resolve_project(tmp_path, "gamma dir") == tmp_path / "gamma dir"
    for bad in ("..", "../x", "", "file.txt", "missing", "escape", "a/b"):
        with pytest.raises(ValueError):
            resolve_project(tmp_path, bad)


def test_tmux_name():
    assert sessions.tmux_name("PPL COUNT") == "rc-PPL_COUNT"
    assert sessions.tmux_name("a.b:c") == "rc-a_b_c"
    assert len("x:" + sessions.tmux_name("z" * 200)) <= 64


def test_session_lifecycle(tmp_path: Path):
    folder = tmp_path / "My Proj"
    folder.mkdir()

    async def run():
        s = await sessions.start(folder, URL_CMD)
        assert await sessions.wait_for_url(s.name, 10) == "https://claude.ai/code/session_TEST"
        again = await sessions.start(folder, URL_CMD)          # reused, not duplicated
        assert again.name == s.name and len(await sessions.list_sessions()) == 1
        assert (await sessions.find(folder)).folder == str(folder)
        await sessions.stop(s.name)
        assert await sessions.list_sessions() == []

    asyncio.run(run())


def test_double_tap_and_name_clash(tmp_path: Path):
    """Two starts at once give one session; folders whose names map to the same tmux name both start."""
    a, b = tmp_path / "a.b", tmp_path / "a_b"
    a.mkdir(), b.mkdir()

    async def run():
        s1, s2 = await asyncio.gather(sessions.start(a, URL_CMD), sessions.start(a, URL_CMD))
        assert s1.name == s2.name and len(await sessions.list_sessions()) == 1
        s3 = await sessions.start(b, URL_CMD)
        assert s3.name != s1.name and (await sessions.find(b)).name == s3.name

    asyncio.run(run())


def test_nasty_folder_names(tmp_path: Path):
    """tmux runs #(…) in a -c path, splits args ending in ';' and goes to the home folder for a style (#[…]): none of it may happen."""
    for name in ("a#(touch PWNED)b", "ends;", "tab\there", "$(touch PWNED2) 'q'", "#[x]", "a ##[x", "#{x}", "a=b"):
        folder = tmp_path / name
        folder.mkdir()

        async def run():
            s = await sessions.start(folder, URL_CMD)
            assert await sessions.wait_for_url(s.name, 10)
            _, pid = await sessions._tmux("display-message", "-p", "-t", f"={s.name}:", "#{pane_pid}")
            assert os.readlink(f"/proc/{pid.strip()}/cwd") == str(folder)
            assert (await sessions.find(folder)).name == s.name
            await sessions.stop(s.name)

        asyncio.run(run())
    assert not list(tmp_path.rglob("PWNED*")) and not list(Path.cwd().glob("PWNED*"))


def test_the_name_of_a_folder_cannot_forge_a_session(tmp_path: Path):
    """tmux prints it as it is, tabs and line breaks too: here it looks like the row of a session `rc-other` in /srv."""
    forging, plain = tmp_path / "a\nrc-other\t" / "srv\t0\nz", tmp_path / "plain"
    forging.mkdir(parents=True), plain.mkdir()

    async def run():
        for folder in (forging, plain):
            await sessions.start(folder, URL_CMD)
        assert {(s.name, s.folder, s.dead) for s in await sessions.list_sessions()} == {
            ("rc-srv_0_z", str(forging), False), ("rc-plain", str(plain), False)}
        assert (await sessions.find(forging)).name == "rc-srv_0_z"

    asyncio.run(run())


def test_start_replaces_dead_session(tmp_path: Path):
    async def run():
        dead = await sessions.start(tmp_path, ["false"])
        assert await sessions.wait_for_url(dead.name, 5) is None and (await sessions.find(tmp_path)).dead
        s = await sessions.start(tmp_path, URL_CMD)
        assert s.name == dead.name and await sessions.wait_for_url(s.name, 10)
        assert [x.dead for x in await sessions.list_sessions()] == [False]

    asyncio.run(run())


def test_wait_for_url_gives_up(tmp_path: Path):
    async def run():
        s = await sessions.start(tmp_path, ["sleep", "60"])
        t0 = asyncio.get_running_loop().time()
        assert await sessions.wait_for_url(s.name, 1) is None
        assert asyncio.get_running_loop().time() - t0 < 3
        await sessions._tmux("kill-session", "-t", f"={s.name}")
        assert await sessions.wait_for_url(s.name, 10) is None      # session gone: returns at once
        assert asyncio.get_running_loop().time() - t0 < 5

    asyncio.run(run())


def test_stop_sigterms_what_ignores_ctrl_c_and_hup(tmp_path: Path, monkeypatch):
    """An MCP server that ignores Ctrl-C and SIGHUP must not outlive stop()."""
    monkeypatch.setattr(sessions, "GRACE", 2.0)
    stubborn = ["sh", "-c", "echo https://claude.ai/code/x; (trap '' INT HUP; exec sleep 300) & sleep 300"]

    async def run():
        s = await sessions.start(tmp_path, stubborn)
        await sessions.wait_for_url(s.name, 10)
        _, pid = await sessions._tmux("display-message", "-p", "-t", f"={s.name}:", "#{pane_pid}")
        tree = sessions._descendants(int(pid))
        assert tree, "expected child processes"
        await sessions.stop(s.name)
        assert [p for p in tree if Path(f"/proc/{p}").exists()] == []

    asyncio.run(run())


def test_stop_lets_main_process_finish_shutdown(tmp_path: Path):
    """claude marks its chats offline only after its children exit: stop() must
    not kill the tmux session (SIGHUP) before the main process is done."""
    done = tmp_path / "shutdown-finished"
    slow = ["sh", "-c", f"trap 'sleep 3; touch \"{done}\"; exit 0' INT; echo https://claude.ai/code/x; "
                        "while :; do sleep 0.1; done"]

    async def run():
        s = await sessions.start(tmp_path, slow)
        await sessions.wait_for_url(s.name, 10)
        await sessions.stop(s.name)
        assert done.exists()
        assert await sessions.list_sessions() == []

    asyncio.run(run())


def test_stop_dead_session_signals_nothing(tmp_path: Path, monkeypatch):
    """A dead pane's pid may since belong to another process: never signal it."""
    monkeypatch.setattr(sessions.os, "kill", lambda *a: pytest.fail("signalled a dead session's pid"))

    async def run():
        s = await sessions.start(tmp_path, ["false"])
        await sessions.wait_for_url(s.name, 5)
        await sessions.stop(s.name)
        assert await sessions.list_sessions() == []

    asyncio.run(run())


def test_an_ended_process_that_nobody_collected_is_gone():
    ended = subprocess.Popen(["true"])
    os.waitid(os.P_PID, ended.pid, os.WEXITED | os.WNOWAIT)                   # it has ended, its entry is still there
    assert Path(f"/proc/{ended.pid}").exists() and sessions._started(ended.pid) is None
    ended.wait()
    assert sessions._started(os.getpid())


def test_login_shell_env_matches_terminal_not_bot(monkeypatch):
    """claude must get the user's terminal env (login shell PATH etc.), never the bot's secrets."""
    monkeypatch.setenv("TELEGRAM_BOT_TOKEN", "leak-me")
    monkeypatch.delenv("SHELL", raising=False)  # falls back to the passwd login shell
    out = subprocess.run(sessions.in_login_shell(["sh", "-c", 'echo "[$TELEGRAM_BOT_TOKEN]|$1|$PATH"', "_", "a b"]),
                         capture_output=True, text=True, timeout=60).stdout.strip().splitlines()[-1]
    token, arg, path = out.split("|")
    assert token == "[]" and arg == "a b"
    for tool in ("npx", "claude", "python3"):  # npx lives in nvm's dir: only the rc files add it
        assert shutil.which(tool, path=path), f"{tool} not on login PATH {path}"
    if Path("/snap/bin").is_dir():
        assert "/snap/bin" in path.split(":")


def test_tmux_server_never_gets_bot_secrets(tmp_path: Path, monkeypatch):
    monkeypatch.setenv("TELEGRAM_BOT_TOKEN", "leak-me")

    async def run():
        await sessions.start(tmp_path, URL_CMD)
        _, env = await sessions._tmux("show-environment", "-g")
        assert "TELEGRAM_BOT_TOKEN" not in env

    asyncio.run(run())


def test_stop_through_login_shell(tmp_path: Path):
    """Ctrl-C must reach claude through the login-shell wrapper and stop() must wait for it."""
    done = tmp_path / "shutdown-finished"
    slow = ["sh", "-c", f"trap 'sleep 2; touch \"{done}\"; exit 0' INT; echo https://claude.ai/code/x; "
                        "while :; do sleep 0.1; done"]

    async def run():
        s = await sessions.start(tmp_path, sessions.in_login_shell(slow))
        assert await sessions.wait_for_url(s.name, 30)
        await sessions.stop(s.name)
        assert done.exists()
        assert await sessions.list_sessions() == []

    asyncio.run(run())


def test_wait_for_url_stops_when_claude_exits(tmp_path: Path):
    """claude exiting early (bad flag, auth, untrusted answered no): don't wait 30 s, and the pane shows why."""
    failing = ["sh", "-c", "echo 'Error: Workspace not trusted.'; exit 1"]

    async def run():
        s = await sessions.start(tmp_path, failing)
        t0 = asyncio.get_running_loop().time()
        assert await sessions.wait_for_url(s.name, 10) is None
        assert asyncio.get_running_loop().time() - t0 < 5
        assert (await sessions.find(tmp_path)).dead
        assert "Workspace not trusted" in await sessions.output(s.name)
        # the error is on row 1 and "Pane is dead" on row 50: tail must skip the blank rows between
        assert "Workspace not trusted" in await sessions.tail(s.name, 5)

    asyncio.run(run())


def test_stop_interactive_needs_two_ctrl_c(tmp_path: Path, monkeypatch):
    """The claude TUI (resumed chats) only arms on the 1st Ctrl-C: stop() must send a 2nd,
    not sit out GRACE and SIGTERM it."""
    monkeypatch.setattr(sessions, "GRACE", 10.0)
    tui = ["sh", "-c", "trap 'trap - INT' INT; echo https://claude.ai/code/x; while :; do sleep 0.1; done"]

    async def run():
        s = await sessions.start(tmp_path, tui, interactive=True)
        await sessions.wait_for_url(s.name, 10)
        t0 = asyncio.get_running_loop().time()
        await sessions.stop(s.name)
        assert asyncio.get_running_loop().time() - t0 < 5
        assert await sessions.list_sessions() == []

    asyncio.run(run())
