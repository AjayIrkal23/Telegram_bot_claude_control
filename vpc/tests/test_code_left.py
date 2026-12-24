"""Nothing that git starts stays behind: not when git ends before its children, not at its limit, not when the browser goes away, when he
stops a search, or when the agent itself is killed. Real processes, of a program that takes the place of git."""
import asyncio
import functools
import os
import signal
import subprocess
import sys
import time
from contextlib import suppress
from pathlib import Path

import pytest
from test_code_world import Repo, do, scenario

from vpc.agent.code import git, search

SOURCE = Path(__file__).resolve().parents[2]
START = "import sys; sys.path.insert(0, sys.argv[1]); from vpc.agent.code import git, search; git.PROGRAM = sys.argv[2]; "
NOTE = "read -r _ _ _ _ group _ < /proc/$$/stat; echo $group >> '{note}'\n"
HANGS = "sleep 77 &\nsleep 77\n"
PROGRAMS = {
    "git ends, its child goes on and holds the output": "sleep 77 &\n",
    "git ends, its child goes on and holds nothing": "sleep 77 > /dev/null 2>&1 < /dev/null &\n",
    "both hang": HANGS,
    "both hang and do not listen": "trap '' TERM HUP INT\n" + HANGS,
}


class Slow:
    """A program in the place of git that writes down in which group of processes it runs."""

    def __init__(self, folder: Path, body: str):
        self.path, self.note = folder / "slow", folder / "groups"
        self.path.write_text("#!/bin/sh\n" + NOTE.format(note=self.note) + body)
        self.path.chmod(0o755)

    def left(self) -> list[str]:
        """What still runs of all those groups."""
        groups = set(self.note.read_text().split()) if self.note.exists() else set()
        found = []
        for stat in Path("/proc").glob("[0-9]*/stat"):
            try:
                name, _, rest = stat.read_text().rpartition(") ")
            except OSError:
                continue
            state, _, group = rest.split()[:3]
            if group in groups and state != "Z":
                found.append(name)
        return found

    def begins(self) -> bool:
        return self._until(lambda: self.note.exists() and bool(self.note.read_text()), 15)

    def ends(self, seconds: float) -> bool:
        return self._until(lambda: not self.left(), seconds)

    @staticmethod
    def _until(true, seconds: float) -> bool:
        end = time.monotonic() + seconds
        while not (now := true()) and time.monotonic() < end:
            time.sleep(0.05)
        return now


@pytest.fixture
def repo(tmp_path):
    home = tmp_path / "home"
    home.mkdir(exist_ok=True)
    return Repo(tmp_path / "p", home)


@pytest.mark.parametrize("body", PROGRAMS.values(), ids=PROGRAMS)
def test_nothing_is_left_of_a_call(tmp_path, monkeypatch, repo, body):
    slow = Slow(tmp_path, body)
    monkeypatch.setattr(git, "PROGRAM", str(slow.path))
    began = time.monotonic()
    try:
        git.run(str(repo.root), "status", timeout=0.5)
    except git.VpcError as error:
        assert error.code == "timeout"
    assert slow.note.exists() and time.monotonic() - began < 5
    assert slow.ends(2), slow.left()


@pytest.mark.parametrize("body", PROGRAMS.values(), ids=PROGRAMS)
def test_nothing_is_left_when_the_agent_is_killed(tmp_path, repo, body):
    """It can do nothing any more then, so the group has to end by itself, soon after the limit of the call."""
    slow = Slow(tmp_path, body)
    code = START + "git.run(sys.argv[3], 'status', timeout=2)"
    agent =subprocess.Popen([sys.executable, "-B", "-c", code, str(SOURCE), str(slow.path), str(repo.root)], stderr=subprocess.DEVNULL)
    assert slow.begins()
    agent.kill()
    agent.wait()
    assert slow.ends(8), slow.left()


@scenario
async def test_the_browser_goes_away_in_the_middle(w, tmp_path):
    repo, slow = Repo(tmp_path / "q", w.home), Slow(tmp_path, HANGS)
    w.patch.setattr(git, "PROGRAM", str(slow.path))
    w.patch.setattr(git, "run", functools.partial(git.run, timeout=1.5))
    asked = asyncio.create_task(w.b.req("code.names", root=str(repo.root)))
    assert await asyncio.to_thread(slow.begins) and slow.left()
    asked.cancel()
    await w.b.close()
    assert await asyncio.to_thread(slow.ends, 5), slow.left()


@pytest.mark.parametrize("how", ["he stops it", "it is killed"])
def test_a_search_that_is_ended_while_it_waits_for_git(tmp_path, monkeypatch, how):
    async def work(w, tmp_path):
        repo, slow = Repo(tmp_path / "q", w.home), Slow(tmp_path, HANGS)
        own = search.command
        code = START + "sys.exit(search.main(sys.argv[3]))"

        def command(**args):
            argv, parse = own(**args)
            return [sys.executable, "-B", "-c", code, str(SOURCE), str(slow.path), argv[-1]], parse
        w.patch.setattr(search, "command", command)
        job = await do(w, "code.search", root=str(repo.root), q="x", case=True, word=False, regex=False, only=[])
        assert await asyncio.to_thread(slow.begins) and slow.left()
        if how == "he stops it":
            assert (await w.b.req("job.cancel", id=job["job"]))["ok"]
            assert await asyncio.to_thread(slow.ends, 4), slow.left()
        else:
            for path in Path("/proc").glob("[0-9]*/cmdline"):
                with suppress(OSError):
                    program, *args = path.read_bytes().split(b"\0")
                    if program == sys.executable.encode() and str(slow.path).encode() in args:
                        os.kill(int(path.parent.name), signal.SIGKILL)
            assert await asyncio.to_thread(slow.ends, git.TIMEOUT + 6), slow.left()
    scenario(work)(tmp_path, monkeypatch)
