"""What the topic `git` and code.diff say (contracts 23.3), with repositories of the test. That none of them starts a program
stands in test_code_harmless.py, and that none stays behind in test_code_left.py."""
import os
import shutil

from test_code_world import Repo, do, refused, scenario, topic

from vpc.agent.code import git

GIT = {"root", "branch", "detached", "ahead", "behind", "rows", "ignored", "more"}


@scenario
async def test_what_git_says(w, tmp_path):
    repo = Repo(tmp_path / "p", w.home)
    empty = await topic(w, "git", path=str(repo.root))
    assert set(empty) == GIT and (empty["branch"], empty["detached"], empty["rows"]) == ("main", False, [])
    for name in ("old name ü.py", "both.py", "work.py", "gone.py", "same.py"):
        repo.write(name, "".join(f"line {i} of {name}\n" for i in range(9)))
    repo.write(".gitignore", "*.log\nnode_modules/\n")
    repo.commit()
    repo.git("mv", "old name ü.py", "new näme.py")
    repo.write("both.py", "staged\n")
    repo.git("add", "both.py")
    repo.write("both.py", "staged, then changed\n")
    repo.write("work.py", "changed\n")
    (repo.root / "gone.py").unlink()
    repo.write("a\nb.txt", "new\n")
    repo.write("x.log", "")
    repo.write("node_modules/deep/a.js", "")
    found = await topic(w, "git", path=str(repo.root / "both.py"))
    assert set(found) == GIT and found["root"] == str(repo.root)
    rows = {row.pop("path"): row for row in found["rows"]}
    assert rows == {"new näme.py": {"index": "R", "work": ".", "from": "old name ü.py"}, "both.py": {"index": "M", "work": "M"},
                    "work.py": {"index": ".", "work": "M"}, "gone.py": {"index": ".", "work": "D"},
                    "a\nb.txt": {"index": ".", "work": "?"}}
    assert found["ignored"] == ["node_modules/", "x.log"] and found["more"] is False
    # the two texts: the last commit under its old name, the index, and the file
    renamed = await do(w, "code.diff", path=str(repo.root / "new näme.py"), base="head")
    assert renamed["from"] == "old name ü.py" and renamed["old"] == renamed["new"]
    both = str(repo.root / "both.py")
    assert (await do(w, "code.diff", path=both, base="index")) == {"old": "staged\n", "new": "staged, then changed\n"}
    assert (await do(w, "code.diff", path=both, base="head"))["old"].startswith("line 0")
    assert (await do(w, "code.diff", path=str(repo.root / "a\nb.txt"), base="head")) == {"old": None, "new": "new\n"}
    gone = await do(w, "code.diff", path=str(repo.root / "gone.py"), base="head")
    assert gone["new"] is None and gone["old"].startswith("line 0")


@scenario
async def test_branches_and_what_is_half_done(w, tmp_path):
    up = Repo(tmp_path / "up", w.home)
    up.write("a.txt", "one\n")
    up.commit()
    own = Repo(tmp_path / "p", w.home)
    own.git("remote", "add", "origin", str(up.root))
    own.git("fetch", "-q", "origin")
    own.git("reset", "-q", "--hard", "origin/main")
    own.git("branch", "-q", "--set-upstream-to=origin/main")
    own.write("a.txt", "mine\n")
    own.commit()
    up.write("a.txt", "theirs\n")
    up.commit()
    own.git("fetch", "-q", "origin")
    found = await topic(w, "git", path=str(own.root))
    assert (found["upstream"], found["ahead"], found["behind"]) == ("origin/main", 1, 1) and "state" not in found
    own.git("merge", "origin/main", fails=True)
    found = await topic(w, "git", path=str(own.root))
    assert found["state"] == "merging" and found["rows"] == [{"path": "a.txt", "index": "U", "work": "U"}]
    assert (await do(w, "code.diff", path=str(own.root / "a.txt"), base="head"))["old"] == "mine\n"
    own.git("merge", "--abort")
    own.git("checkout", "-q", "--detach")
    found = await topic(w, "git", path=str(own.root))
    assert found["detached"] is True and own.git("rev-parse", "HEAD").startswith(found["branch"]) and found["branch"]
    # a second worktree has a file .git, and its half done work lies elsewhere
    own.git("worktree", "add", "-q", str(tmp_path / "second"), "-b", "side", "main")
    second = Repo.__new__(Repo)
    second.root, second.home = tmp_path / "second", w.home
    second.git("merge", "origin/main", fails=True)
    found = await topic(w, "git", path=str(tmp_path / "second"))
    assert (found["branch"], found["state"]) == ("side", "merging")


@scenario
async def test_why_there_is_nothing_to_see(w, tmp_path):
    plain = tmp_path / "plain"
    plain.mkdir()
    (plain / "a.txt").write_text("x")
    assert await topic(w, "git", path=str(plain)) == {"root": None, "why": "none"}
    assert await refused(w, "code.diff", path=str(plain / "a.txt"), base="head") == ("refused", "none")
    repo = Repo(tmp_path / "p", w.home)
    path = repo.write("a.txt", "x")
    repo.commit()
    own = git.environment
    # git's own switch for its tests: this folder belongs to somebody else
    w.patch.setattr(git, "environment", lambda root: own(root) | {"GIT_TEST_ASSUME_DIFFERENT_OWNER": "1"})
    assert await topic(w, "git", path=str(repo.root)) == {"root": None, "why": "not_yours"}
    assert await refused(w, "code.diff", path=str(path), base="head") == ("refused", "not_yours")
    assert (await do(w, "code.names", root=str(repo.root)))["names"] == ["a.txt"]          # the plain walk finds it
    w.patch.setattr(git, "environment", own)
    w.patch.setattr(git, "PROGRAM", "no-such-git")
    assert await topic(w, "git", path=str(repo.root)) == {"root": None, "why": "no_git"}
    assert (await do(w, "code.names", root=str(repo.root)))["names"] == ["a.txt"]
    w.patch.setattr(git, "PROGRAM", "git")
    (repo.root / ".git" / "config").write_text("[broken")
    assert await topic(w, "git", path=str(repo.root)) == {"root": None, "why": "failed"}
    assert (await topic(w, "git"))["code"] == "bad_args"
    outer = Repo(tmp_path / "outer", w.home)            # a broken one inside a good one: git would answer for the good one
    outer.write("broken/.git/HEAD", "ref: refs/heads/main\n")
    outer.write("broken/b.txt", "x")
    assert await topic(w, "git", path=str(outer.root / "broken")) == {"root": None, "why": "failed"}
    assert (await do(w, "code.names", root=str(outer.root / "broken")))["names"] == ["b.txt"]


@scenario
async def test_what_cannot_be_compared(w, tmp_path):
    repo = Repo(tmp_path / "p", w.home)
    repo.write("a.bin", "text\n")
    repo.write("big.txt", "x" * (2 * 1024 * 1024 + 1))
    repo.commit()
    (repo.root / "a.bin").write_bytes(b"\0")
    repo.write("big.txt", "x")
    (repo.root / "link").symlink_to("a.bin")
    assert await refused(w, "code.diff", path=str(repo.root / "a.bin"), base="head") == ("refused", "binary")
    assert await refused(w, "code.diff", path=str(repo.root / "big.txt"), base="head") == ("refused", "large")
    assert await do(w, "code.diff", path=str(repo.root / "link"), base="head") == {"old": None, "new": "a.bin"}


@scenario
async def test_a_repository_inside_that_has_moved_on(w, tmp_path):
    """It stands among the changes, so a tap on it says what git itself says: from which commit to which."""
    inner, outer = Repo(tmp_path / "inner", w.home), Repo(tmp_path / "outer", w.home)
    inner.write("a.txt", "one\n")
    inner.commit()
    outer.git("-c", "protocol.file.allow=always", "submodule", "add", "-q", str(inner.root), "sub")
    outer.commit()
    path, before = outer.root / "sub", inner.git("rev-parse", "HEAD").strip()
    sub = Repo.__new__(Repo)
    sub.root, sub.home = path, w.home
    sub.write("a.txt", "two\n")
    sub.commit()
    after = sub.git("rev-parse", "HEAD").strip()
    assert (await topic(w, "git", path=str(outer.root)))["rows"] == [{"path": "sub", "index": ".", "work": "M"}]
    says = {"old": f"Subproject commit {before}\n", "new": f"Subproject commit {after}\n"}
    assert await do(w, "code.diff", path=str(path), base="head") == says == await do(w, "code.diff", path=str(path), base="index")
    (outer.root / "plain").mkdir()
    assert await refused(w, "code.diff", path=str(outer.root / "plain"), base="head") == ("refused", "binary")
    outer.write("s*", "a name and no pattern\n")
    for base in ("head", "index"):
        assert await do(w, "code.diff", path=str(outer.root / "s*"), base=base) == {"old": None, "new": "a name and no pattern\n"}
    (outer.root / "s*").unlink()
    # one that is gone, and a file whose place a folder has taken
    shutil.rmtree(path)
    (outer.root / ".gitmodules").unlink()
    (outer.root / ".gitmodules").mkdir()
    rows = (await topic(w, "git", path=str(outer.root)))["rows"]
    assert [(row["path"], row["work"]) for row in rows] == [(".gitmodules", "D"), ("sub", "D")]
    assert await do(w, "code.diff", path=str(path), base="head") == {"old": says["old"], "new": None}
    taken = await do(w, "code.diff", path=str(outer.root / ".gitmodules"), base="head")
    assert taken["new"] is None and "sub" in taken["old"]


@scenario
async def test_renamed_from_a_name_that_is_no_utf_8(w, tmp_path):
    repo = Repo(tmp_path / "p", w.home)
    with open(os.path.join(os.fsencode(repo.root), b"caf\xe9.txt"), "w") as file:
        file.write("a line\n" * 9)
    repo.commit()
    os.rename(os.path.join(os.fsencode(repo.root), b"caf\xe9.txt"), repo.root / "café.txt")
    repo.git("add", "-A")
    found = await do(w, "code.diff", path=str(repo.root / "café.txt"), base="head")
    assert found == {"old": "a line\n" * 9, "new": "a line\n" * 9, "from": "caf\ufffd.txt"}


@scenario
async def test_two_thousand_rows_and_no_more(w, tmp_path):
    repo = Repo(tmp_path / "p", w.home)
    for i in range(2001):
        repo.write(f"f{i:04}.txt", "")
    found = await topic(w, "git", path=str(repo.root))
    assert len(found["rows"]) == 2000 and found["more"] is True


@scenario
async def test_everything_needs_the_unlock(w, tmp_path):
    (tmp_path / "a.txt").write_text("x")
    w.root.unlocked.clear()
    locked = await w.browser()
    at, search = str(tmp_path / "a.txt"), {"q": "x", "case": True, "word": False, "regex": False, "only": []}
    for act, args in {"code.open": {"path": at}, "code.save": {"path": at, "text": "", "sha256": ""}, "code.diff": {"path": at, "base": "head"},
                      "code.names": {"root": str(tmp_path)}, "code.search": {"root": str(tmp_path), **search}}.items():
        assert (await locked.req(act, **args))["code"] == "locked"
    for name, args in {"code_files": {"paths": [at]}, "git": {"path": at}}.items():
        assert (await locked.ask("sub", topic=name, args=args))["code"] == "locked"
