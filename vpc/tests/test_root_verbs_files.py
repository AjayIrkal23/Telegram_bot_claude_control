"""rfiles.*: every answer in the shape of contracts 10.3, and jobs with their rows. The files are real, in a folder of
the test and as its own user."""

import grp
import hashlib
import os
import pwd

import pytest

from vpc.common.protocol import b64u
from vpc.tests.fixtures.rootlab import browser, lab, refused, scenario, telegram  # noqa: F401

ME, OURS = pwd.getpwuid(os.getuid()).pw_name, grp.getgrgid(os.getgid()).gr_name


@pytest.fixture
def folder(tmp_path):
    home = tmp_path / "work"
    (home / "sub").mkdir(parents=True)
    (home / "a.txt").write_text("hello\n")
    (home / "sub" / "b.bin").write_bytes(bytes(range(256)) * 2000)
    return home


async def job(it, answer: dict) -> dict:
    """The job as it ended."""
    assert set(answer) == {"job"}
    find = lambda: next(j for j in it.core.jobs.all() if j["id"] == answer["job"])  # noqa: E731
    await it.settle(lambda: find()["state"] != "running", 20)
    return find()


@scenario
async def test_looking(lab, folder):
    async with lab() as it:
        args = {"path": str(folder), "hidden": False, "sort": "name", "desc": False, "page": 0}
        listed = await it.verb("rfiles.list", args)
        assert set(listed) == {"path", "parent", "entries", "total", "page_size"}
        assert [entry["name"] for entry in listed["entries"]] == ["sub", "a.txt"]
        assert set(listed["entries"][1]) == {"name", "type", "size", "mtime", "mode", "owner"}
        seen = await it.verb("rfiles.stat", {"path": str(folder / "a.txt")})
        assert {
            "path",
            "name",
            "type",
            "size",
            "mtime",
            "mode",
            "owner",
            "group",
            "mime",
            "can_read",
            "can_write",
        } == set(seen)
        read = await it.verb("rfiles.read", {"path": str(folder / "a.txt"), "offset": 0, "limit": 100, "tail": False})
        assert read == {
            "text": "hello\n",
            "size": 6,
            "binary": False,
            "sha256": hashlib.sha256(b"hello\n").hexdigest(),
        }
        await refused(it.verb("rfiles.stat", {"path": str(folder / "gone")}), "not_found")
        assert it.argvs() == []


@scenario
async def test_changing(lab, folder):
    async with lab() as it:
        path = str(folder / "a.txt")
        sha = hashlib.sha256(b"hello\n").hexdigest()
        await it.verb("rfiles.write", {"path": path, "text": "new\n", "sha256": sha})
        await refused(it.verb("rfiles.write", {"path": path, "text": "x", "sha256": sha}), "busy")
        await it.verb("rfiles.mkdir", {"path": str(folder / "made")})
        await it.verb("rfiles.rename", {"path": path, "name": "b.txt"})
        assert (folder / "b.txt").read_text() == "new\n" and (folder / "made").is_dir()
        await refused(it.verb("rfiles.rename", {"path": str(folder / "b.txt"), "name": "sub"}), "refused")
        args = {"items": [str(folder / "b.txt")], "mode": "0600", "recursive": False}
        await it.verb("rfiles.chmod", args)
        assert (folder / "b.txt").stat().st_mode & 0o777 == 0o600
        args = {"items": [str(folder / "sub")], "owner": ME, "group": OURS, "recursive": True}
        error = await refused(it.verb("rfiles.chown", args), "refused")
        assert error.extra["reason"] == "typed"
        assert await it.verb("rfiles.chown", {**args, "typed": "sub"}) == {"done": 2}
        await refused(it.verb("rfiles.delete", {"items": [str(folder / "sub")]}), "refused")
        await it.verb("rfiles.delete", {"items": [str(folder / "sub")], "typed": "sub"})
        assert sorted(p.name for p in folder.iterdir()) == ["b.txt", "made"]


@pytest.mark.parametrize("path", ["/tmp/../etc/shadow", "etc", "", "/a\0b", "/.."])
@scenario
async def test_paths_that_are_none(lab, path):
    """Checked before any verb, and once more in the shared code."""
    async with lab() as it:
        phone = await it.ready()
        for act, args in (
            ("rfiles.stat", {"path": path}),
            ("rfiles.delete", {"items": [path]}),
            ("rfiles.download", {"items": [path]}),
            ("rfiles.upload", {"dir": path, "name": "x", "size": 1, "mtime": 1, "overwrite": False}),
            ("rfiles.copy", {"items": [path], "dest": "/tmp", "overwrite": False}),
            ("rfiles.stat", {"path_b": b64u(path.encode())}),
        ):
            await refused(phone.act(act, args), "bad_args")
        await refused(it.core.areas.verbs["rfiles.stat"](None, {"path": path}, {}), "bad_args")


@scenario
async def test_the_whole_disk_by_no_action(lab):
    async with lab() as it:
        for act, args in (
            ("rfiles.delete", {"items": ["/"], "typed": ""}),
            ("rfiles.move", {"items": ["/"], "dest": "/tmp", "overwrite": True}),
            ("rfiles.chown", {"items": ["/."], "owner": ME, "group": OURS, "recursive": True, "typed": ""}),
            ("rfiles.chmod", {"items": ["//"], "mode": "777", "recursive": True, "typed": ""}),
        ):
            await refused(it.verb(act, args), "refused")


# jobs


@scenario
async def test_copy_and_move_are_jobs(lab, folder):
    async with lab() as it:
        phone = await it.ready()
        args = {"items": [str(folder / "a.txt"), str(folder / "sub")], "dest": str(folder.parent), "overwrite": False}
        done = await job(it, (await phone.act("rfiles.copy", args))["result"])
        assert done["state"] == "done" and done["kind"] == "rfiles.copy" and done["root"] is True
        assert done["title"] == "Copy a.txt and 1 more" and (folder.parent / "sub" / "b.bin").stat().st_size == 512000
        again = await job(it, await it.verb("rfiles.copy", args))
        assert again["state"] == "failed" and "there already" in again["line"]
        (folder / "to").mkdir()
        args = {"items": [str(folder / "a.txt")], "dest": str(folder / "to"), "overwrite": False}
        assert (await job(it, await it.verb("rfiles.move", args)))["state"] == "done"
        assert (folder / "to" / "a.txt").exists() and not (folder / "a.txt").exists()


@scenario
async def test_search_and_sizes_bring_rows(lab, folder):
    async with lab() as it:
        found = await job(it, await it.verb("rfiles.search", {"root": str(folder), "q": "hell", "content": True}))
        (row,) = found["rows"]
        assert row["path"] == str(folder / "a.txt") and row["line"] == 1 and row["text"] == "hello"
        assert set(row) == {"path", "type", "size", "mtime", "line", "text"}
        named = await job(it, await it.verb("rfiles.search", {"root": str(folder), "q": "B.BIN", "content": False}))
        assert [row["path"] for row in named["rows"]] == [str(folder / "sub" / "b.bin")]
        sizes = await job(it, await it.verb("rfiles.du", {"path": str(folder)}))
        assert {row["path"] for row in sizes["rows"]} == {str(folder), str(folder / "sub")}
        assert all(set(row) == {"path", "bytes"} for row in sizes["rows"])
        await refused(it.verb("rfiles.search", {"root": str(folder), "q": "", "content": False}), "bad_args")
