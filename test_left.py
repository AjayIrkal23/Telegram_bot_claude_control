"""What stays behind: of a login that is replaced or given up, and of a run of these tests that fails or is killed. Each test
counts the programs that have its home folder."""
import asyncio
import os
import signal
import subprocess
import sys
import time
from pathlib import Path

import pytest

import account
import github
import sessions
from leftovers import programs

FAKE = """#!/bin/sh
trap '' HUP                             # it ignores that tmux hangs up
echo "First copy your one-time code: AB12-CD34"
echo "https://claude.com/cai/oauth/authorize?state=$$"
while :; do sleep 0.1; done
"""


def fake_home(home: Path) -> None:
    (home / "bin").mkdir(parents=True)
    (home / ".zshrc").touch()                                               # without one zsh asks its questions for new users
    (home / "bin/fake").write_text(FAKE)
    (home / "bin/fake").chmod(0o755)
    account.CLAUDE = github.GH = str(home / "bin/fake")


async def begin(login) -> None:
    assert await (login.start("a@example.com") if login is account else login.start())


async def gone(what, seconds: float) -> bool:
    end = time.monotonic() + seconds
    while left := what():
        if time.monotonic() > end:
            print(left)
            return False
        await asyncio.sleep(0.05)
    return True


@pytest.mark.parametrize("login", [account, github])
def test_a_login_that_is_replaced_or_given_up_leaves_nothing(login, tmp_path: Path, monkeypatch):
    monkeypatch.setenv("HOME", str(tmp_path))
    monkeypatch.setattr(account, "CLAUDE", "")
    monkeypatch.setattr(github, "GH", "")
    fake_home(tmp_path)

    def running() -> dict[int, str]:
        return {pid: line for pid, line in programs(tmp_path).items() if "bin/fake" in line and "tmux" not in line}

    async def run():
        await begin(login)
        first = running()
        assert first
        monkeypatch.setattr(login, "WAITS", 2)
        await begin(login)                                                  # begun anew: nothing of the first is left
        assert not set(first) & set(running()) and running()
        assert await gone(running, 8)                                       # and nobody comes back to this one
        assert await sessions.list_sessions() == []

    asyncio.run(run())


def waits_for_ever():
    """No test of its own: the run that is killed below. It begins both logins, says so, and stays, or fails."""
    fake_home(Path.home())
    asyncio.run(begin(account))
    asyncio.run(begin(github))
    (Path.home() / "ready").touch()
    assert os.environ["LEFT"] != "fails"
    time.sleep(60)


@pytest.mark.parametrize("how", ["fails", signal.SIGINT, signal.SIGTERM, signal.SIGKILL])
def test_nothing_stays_of_a_run_that_fails_or_is_killed(how, tmp_path: Path):
    home = tmp_path / "home"
    line = [sys.executable, "-m", "pytest", "-q", "-p", "no:cacheprovider", "--basetemp", str(tmp_path / "base"), "-o", "python_functions=waits_for_ever",
            __file__]
    run = subprocess.Popen(line, env={**os.environ, "HOME": str(home), "LEFT": str(how)}, cwd=Path(__file__).parent, stdout=subprocess.DEVNULL)
    try:
        end = time.monotonic() + 40
        while not (home / "ready").exists():
            assert run.poll() is None and time.monotonic() < end
            time.sleep(0.05)
        if how == "fails":
            assert run.wait(20) == 1
        else:
            assert sum("bin/fake" in line for line in programs(home).values()) >= 2
            run.send_signal(how)
        assert asyncio.run(gone(lambda: programs(home), 15))
    finally:
        run.kill()
        run.wait()
