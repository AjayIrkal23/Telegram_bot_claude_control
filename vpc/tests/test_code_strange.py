"""Folders that somebody made to be strange, or that are so by chance: pipes, endless names, thousands of filters. Looking at them
changes nothing, and one of them does not take the answer away from the others."""
import os
import subprocess
import sys
import time

import pytest
from test_code_left import SOURCE
from test_code_world import Repo, do, refused, scenario, search, topic

from vpc.agent.code import search as search_program
from vpc.agent.code.names import names
from vpc.agent.code.text import read
from vpc.agent.outbox import MESSAGE, dump
from vpc.common.protocol import VpcError


@pytest.fixture
def waiting(tmp_path):
    """A program that waits at a named pipe until somebody reads. Opened and closed again, it would end by SIGPIPE."""
    folder = tmp_path / "plain"
    folder.mkdir()
    (folder / "a.txt").write_text("found\n")
    os.mkfifo(folder / "pipe")
    writer = subprocess.Popen(["/bin/sh", "-c", 'echo hello > "$1"', "sh", str(folder / "pipe")], stderr=subprocess.DEVNULL)
    yield folder, writer
    writer.kill()
    writer.wait()


def test_a_program_that_waits_at_a_pipe_goes_on_waiting(tmp_path, monkeypatch, waiting):
    folder, writer = waiting

    async def work(w, _):
        assert [row["path"] for row in (await search(w, folder, "found"))["rows"]] == ["a.txt"]
        assert await refused(w, "code.open", path=str(folder / "pipe")) == ("refused", "binary")
        assert (await topic(w, "code_files", paths=[str(folder / "pipe")]))["rows"] == [{"path": str(folder / "pipe"), "gone": True}]
        time.sleep(0.3)
        assert writer.poll() is None, "it was woken up"
    scenario(work)(tmp_path, monkeypatch)


def test_a_file_that_becomes_a_pipe_between_two_looks(tmp_path, monkeypatch):
    """It would open as an empty text, and his next saving would go over nothing he has seen."""
    path, own = tmp_path / "a.txt", os.stat
    path.write_text("x")

    def swap(*args, **more):
        found = own(*args, **more)
        monkeypatch.setattr(os, "stat", own)
        path.unlink()
        os.mkfifo(path)
        return found
    monkeypatch.setattr(os, "stat", swap)
    with pytest.raises(VpcError) as error:
        read(str(path))
    assert error.value.extra == {"reason": "binary"}


def test_names_that_grow_on_their_way(tmp_path):
    """JSON writes some signs with six letters, and an emoji with twelve."""
    for i in range(8000):
        (tmp_path / f"{i:05}{chr(1) * 245}").touch()
    found = names(str(tmp_path))
    assert found["more"] is True and 3000 < len(found["names"]) < 8000 and len(dump(found)) < MESSAGE


@scenario
async def test_rows_that_grow_on_their_way(w, tmp_path):
    """The topic `jobs` sends the rows of the last three searches and of one that runs, in one message."""
    folder = tmp_path / "/".join(["signs", *[chr(1) * 250] * 6])
    folder.mkdir(parents=True)
    (folder / "a.txt").write_text("found\n" * 2000)
    job = await search(w, tmp_path / "signs", "found")
    assert job["state"] == "done" and job["line"].startswith("More than ") and 100 < len(job["rows"]) < 1000
    assert 4 * len(dump(job)) < MESSAGE
    (tmp_path / "usual").mkdir()
    (tmp_path / "usual" / "a.txt").write_text(("ಕ" * 400 + "\n") * 1000)            # a thousand full rows in his own script do fit
    job = await search(w, tmp_path / "usual", "ಕ")
    assert len(job["rows"]) == 1000 and job["line"] == "1 file searched" and 4 * len(dump(job)) < MESSAGE


@scenario
async def test_a_search_says_why_it_could_not_look(w, tmp_path):
    repo = Repo(tmp_path / "p", w.home)
    repo.write("a.txt", "found")
    own = search_program.command
    code = ("import functools, sys; sys.path.insert(0, sys.argv[1]); from vpc.agent.code import git, search; git.run = functools.partial(git.run, timeout=0.5); "
            "git.PROGRAM = sys.argv[2]; sys.exit(search.main(sys.argv[3]))")
    (tmp_path / "slow").write_text("#!/bin/sh\nexec sleep 30\n")
    (tmp_path / "slow").chmod(0o755)

    def command(**args):
        argv, parse = own(**args)
        return [sys.executable, "-B", "-c", code, str(SOURCE), str(tmp_path / "slow"), argv[-1]], parse
    w.patch.setattr(search_program, "command", command)
    job = await search(w, repo.root, "found")
    assert (job["state"], job["line"], job["rows"]) == ("failed", "git did not answer within 10 s.", [])


@scenario
async def test_more_filters_than_a_command_can_name(w, tmp_path):
    repo = Repo(tmp_path / "p", w.home)
    path = repo.write("a.txt", "x")
    repo.commit()
    with open(repo.root / ".git" / "config", "a", encoding="utf-8") as file:
        file.writelines(f'[filter "{"n" * 200}{i}"]\n\tclean = x\n' for i in range(9000))
    assert await topic(w, "git", path=str(repo.root)) == {"root": None, "why": "failed"}
    assert await refused(w, "code.diff", path=str(path), base="head") == ("failed", "failed")
    assert (await do(w, "code.names", root=str(repo.root)))["names"] == ["a.txt"]           # the plain walk finds it
