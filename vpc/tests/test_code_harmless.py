"""Does a repository that somebody sent him start a program because he looks at it (contracts 23.3, security.md 4, rule 18)?
Each test also shows that plain git does run it, so that the trap is a real one."""
import os
import time
from contextlib import suppress
from pathlib import Path

import pytest
from test_code_world import Repo

from vpc.agent.code import diff, git, names, status


def program(repo: Repo, word: str, then: str = "cat") -> str:
    """A program that leaves a file behind when somebody runs it, and answers like a filter."""
    path = repo.home / f"{word}.sh"
    path.write_text(f"#!/bin/sh\ntouch '{repo.home}/ran-{word}'\n{then}\n")
    path.chmod(0o755)
    return str(path)


def ran(repo: Repo) -> list[str]:
    return sorted(path.name for path in repo.home.glob("ran-*"))


def touch_later(path, text: str) -> None:
    """The same size and another time, so that git has to read the file, and so to ask its filter."""
    path.write_text(text)
    os.utime(path, (time.time() + 5, time.time() + 5))


def hook(repo: Repo) -> None:
    for name in ("post-index-change", "fsmonitor-watchman"):
        (repo.home / "hooks").mkdir(exist_ok=True)
        os.replace(program(repo, "hook"), repo.home / "hooks" / name)


HOSTILE = {
    "fsmonitor": lambda repo: repo.git("config", "core.fsmonitor", program(repo, "fsmonitor")),
    "clean": lambda repo: repo.git("config", "filter.evil.clean", program(repo, "clean")),
    "process": lambda repo: repo.git("config", "filter.evil.process", program(repo, "process")),
    "an equals sign": lambda repo: repo.git("config", "filter.a=b.clean", program(repo, "equals")),
    "a dot": lambda repo: repo.git("config", "filter.a.b.clean", program(repo, "dot")),
    "required": lambda repo: (repo.git("config", "filter.evil.clean", program(repo, "required")),
                              repo.git("config", "filter.evil.required", "true")),
    "textconv": lambda repo: repo.git("config", "diff.evil.textconv", program(repo, "textconv")),
    "external": lambda repo: repo.git("config", "diff.external", program(repo, "external")),
    "hook": lambda repo: (repo.git("config", "core.hooksPath", str(repo.home / "hooks")), hook(repo)),
    "an included file": lambda repo: (repo.write("more.cfg", f'[filter "evil"]\n\tclean = {program(repo, "included")}\n'),
                                      repo.git("config", "include.path", "../more.cfg")),
    "a worktree of its own": lambda repo: (repo.git("config", "extensions.worktreeConfig", "true"),
                                           repo.git("config", "--worktree", "filter.evil.clean", program(repo, "worktree"))),
    "his name for it": lambda repo: repo.git("config", "filter.mine.clean", program(repo, "mine")),
    "no name at all": lambda repo: repo.git("config", "filter..clean", program(repo, "nameless")),
}


@pytest.fixture(autouse=True)
def home(tmp_path, monkeypatch):
    monkeypatch.setenv("HOME", str(tmp_path / "home"))
    monkeypatch.delenv("XDG_CONFIG_HOME", raising=False)
    (tmp_path / "home").mkdir()
    yield tmp_path / "home"
    assert running(tmp_path) == [], "it is still running after the test"


def running(folder) -> list[bytes]:
    found = []
    for path in Path("/proc").glob("[0-9]*/cmdline"):
        with suppress(OSError):
            if os.fsencode(folder) in (line := path.read_bytes()):
                found.append(line)
    return found


@pytest.mark.parametrize("name", HOSTILE)
def test_a_repository_starts_no_program(tmp_path, home, name):
    (home / ".gitconfig").write_text('[filter "mine"]\n\tclean = cat\n')
    repo = Repo(tmp_path / "sent", home)
    path = repo.write("a.x", "one\n")
    repo.commit()
    repo.write(".git/info/attributes", "*.x filter=evil diff=evil\nb.x filter=a=b\nc.x filter=a.b\nd.x filter=mine\ne.x filter=\n")
    files = ("a.x", "b.x", "c.x", "d.x", "e.x")
    for other in files[1:]:
        repo.write(other, "one\n")
    repo.git("add", "-A")
    HOSTILE[name](repo)
    for other in files:
        touch_later(repo.root / other, "two\n")
    before = (repo.root / ".git" / "index").read_bytes()
    found = status.topic(str(repo.root), [])
    assert {row["path"] for row in found["rows"]} >= set(files)
    assert diff.diff(str(path), "head", []) == {"old": "one\n", "new": "two\n"}
    assert diff.diff(str(path), "index", []) == {"old": "one\n", "new": "two\n"}
    assert "a.x" in names.names(str(repo.root))["names"]
    assert ran(repo) == [], "a program of the repository ran"
    # nothing was written there either: Claude may commit in this moment
    assert (repo.root / ".git" / "index").read_bytes() == before and not (repo.root / ".git" / "index.lock").exists()
    if name == "external":
        repo.git("diff", fails=True)
    elif name == "textconv":
        repo.git("diff", "--textconv", fails=True)
    else:
        repo.git("status", fails=True)
        repo.git("add", "-A", fails=True)
    assert ran(repo) != [], "the trap of this test does not work"


@pytest.mark.parametrize("knows", [True, False], ids=["", "git 2.34 on girni does not know GIT_NO_LAZY_FETCH"])
def test_a_repository_that_would_fetch(tmp_path, home, monkeypatch, knows):
    """A part of it is missing, and its settings say with which program to get it."""
    if not knows:
        own = git.environment
        monkeypatch.setattr(git, "environment", lambda root: {key: value for key, value in own(root).items() if key != "GIT_NO_LAZY_FETCH"})
    repo = Repo(tmp_path / "sent", home)
    path = repo.write("a.txt", "one\n")
    repo.commit()
    blob = repo.git("rev-parse", "HEAD:a.txt").strip()
    (repo.root / ".git" / "objects" / blob[:2] / blob[2:]).unlink()
    for key, value in {"remote.origin.url": f"ext::{program(repo, 'fetch', 'exit 1')}", "remote.origin.promisor": "true",
                       "remote.origin.partialclonefilter": "blob:none", "extensions.partialClone": "origin",
                       "core.repositoryFormatVersion": "1", "protocol.ext.allow": "always"}.items():
        repo.git("config", key, value)
    touch_later(path, "two\n")
    status.topic(str(repo.root), [])
    assert diff.diff(str(path), "head", [])["old"] is None
    assert ran(repo) == [] and running(tmp_path) == []
    repo.git("cat-file", "blob", blob, fails=True)
    assert ran(repo) == ["ran-fetch"]


def test_a_repository_inside(tmp_path, home):
    """A submodule has settings of its own, which git reads when it asks whether something changed in there."""
    inner = Repo(tmp_path / "inner", home)
    inner.write("a.x", "one\n")
    inner.commit()
    outer = Repo(tmp_path / "outer", home)
    outer.git("-c", "protocol.file.allow=always", "submodule", "add", "-q", str(inner.root), "sub")
    outer.commit()
    sub, module = outer.root / "sub", outer.root / ".git" / "modules" / "sub"
    with open(module / "config", "a", encoding="utf-8") as file:
        file.write(f'[filter "evil"]\n\tclean = {program(outer, "submodule")}\n')
    (module / "info").mkdir(exist_ok=True)
    (module / "info" / "attributes").write_text("*.x filter=evil\n")
    touch_later(sub / "a.x", "two\n")
    assert status.topic(str(outer.root), [])["rows"] == []
    assert "sub/a.x" in names.names(str(outer.root))["names"]       # but its files are found
    assert status.topic(str(sub), [])["rows"] == [{"path": "a.x", "index": ".", "work": "M"}]
    assert (same := diff.diff(str(sub), "head", []))["old"] == same["new"]
    assert ran(outer) == []
    outer.git("status")
    assert ran(outer) == ["ran-submodule"]


def test_his_own_filter_goes_on_working(tmp_path, home):
    """As git-lfs: set up in his own settings, for every repository. Unless this one tells git-lfs what to run, which
    git-lfs 3.7 does (seen on 23 December)."""
    repo = Repo(tmp_path / "mine", home)
    (home / ".gitconfig").write_text(f'[filter "mine"]\n\tclean = {program(repo, "own")}\n')
    path = repo.write("a.x", "one\n")
    repo.write(".gitattributes", "*.x filter=mine\n")
    repo.commit()
    (home / "ran-own").unlink()
    touch_later(path, "one\n")
    assert status.topic(str(repo.root), [])["rows"] == []
    assert ran(repo) == ["ran-own"]
    (home / "ran-own").unlink()
    repo.git("config", "lfs.Extension.evil.clean", "whatever")
    status.topic(str(repo.root), [])
    assert ran(repo) == []
