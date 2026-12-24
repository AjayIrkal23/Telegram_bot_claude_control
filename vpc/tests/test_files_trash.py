"""files.trash, .trash_list, .restore, .trash_empty with GNOME's own program, on a session bus and in a home folder of the
test's own (data/term_files/bus.py): his trash is never met."""
import asyncio
import os

import pytest
from test_agent_core_world import World
from test_files_area import do, refused

from vpc.agent.areas import files
from vpc.agent.files import trash
from vpc.common.protocol import b64u
from vpc.tests.data.term_files.bus import private_desktop  # noqa: F401


def scenario(work):
    def test(private_desktop, tmp_path):  # noqa: F811
        async def run():
            async with World(areas={"files": files}, env=private_desktop) as w:
                w.b = await w.browser(unlocked=True)
                folder = tmp_path / "home/docs"
                folder.mkdir()
                env = await w.app.ctx.env()
                assert env["XDG_DATA_HOME"].startswith(str(tmp_path)) and env["HOME"].startswith(str(tmp_path))
                await work(w, folder)
        asyncio.run(run())
    test.__name__, test.__doc__ = work.__name__, work.__doc__
    return test


@scenario
async def test_away_and_back_again(w, folder):
    names = ["a b.txt", "line\nbreak\tx.txt", "100%.txt", ".hidden", "x trash::deletion-date=y", "-rf", "back\\slash"]
    for name in names:
        (folder / name).write_text(name)
    raw = os.path.join(os.fsencode(folder), b"caf\xe9.txt")
    with open(raw, "wb"):
        pass
    (folder / "in").mkdir()
    (folder / "in/deep.txt").write_text("deep")
    (folder / "link").symlink_to("/etc/passwd")
    items = [str(folder / name) for name in [*names, "in", "link"]]
    assert await do(w, "files.trash", items=items, items_b=[b64u(raw)]) == {"done": 10}
    assert os.listdir(folder) == [] and os.path.exists("/etc/passwd")
    found = (await do(w, "files.trash_list"))["rows"]
    assert all(set(row) == {"uri", "name", "path", "type", "size", "deleted"} for row in found)
    assert {row["path"] for row in found} == {*items, f"{folder}/caf\ufffd.txt"}
    by_name = {row["name"]: row for row in found}
    assert by_name["in"]["type"] == "dir" and by_name["a b.txt"]["size"] == 7 and by_name["a b.txt"]["deleted"].startswith("20")
    assert await do(w, "files.restore", uris=[row["uri"] for row in found]) == {"done": 10}
    for name in names:
        assert (folder / name).read_text() == name
    assert os.path.exists(raw) and (folder / "in/deep.txt").read_text() == "deep" and (folder / "link").is_symlink()
    assert (await do(w, "files.trash_list"))["rows"] == []


@scenario
async def test_nothing_is_overwritten_on_the_way_back(w, folder):
    note = folder / "note.txt"
    note.write_text("old")
    await do(w, "files.trash", items=[str(note)])
    note.write_text("new")
    row, = (await do(w, "files.trash_list"))["rows"]
    assert await refused(w, "files.restore", uris=[row["uri"]]) == ("refused", "exists")
    assert note.read_text() == "new" and len((await do(w, "files.trash_list"))["rows"]) == 1
    await do(w, "files.trash", items=[str(note)])                       # the same name twice: both lie there
    rows = (await do(w, "files.trash_list"))["rows"]
    assert [row["path"] for row in rows] == [str(note)] * 2 and len({row["uri"] for row in rows}) == 2


@scenario
async def test_what_cannot_be_thrown_away_stays_and_is_named(w, folder):
    (folder / "good").touch()
    shut = folder / "shut"
    shut.mkdir()
    (shut / "stays").write_text("x")
    shut.chmod(0o500)
    try:
        answer = await w.b.req("files.trash", items=[str(folder / "good"), str(shut / "stays")])
        assert answer["code"] == "refused" and answer["extra"] == {"done": 1, "reason": "permission"}
        assert not (folder / "good").exists() and (shut / "stays").read_text() == "x"
        assert await refused(w, "files.trash", items=[str(folder / "never")]) == ("not_found", "gone")
        for whole in ("/", "//", "/."):                     # refused here, before gio is asked
            assert (await w.b.req("files.trash", items=[whole]))["msg"] == "Not the whole disk."
    finally:
        shut.chmod(0o700)


@scenario
async def test_a_disk_without_a_trash(w, folder):
    """mercy's /dev/shm and /run are such: the page offers to delete for good then."""
    path = f"/dev/shm/vpct-{os.getpid()}"
    with open(path, "w"):
        pass
    try:
        answer = await w.b.req("files.trash", items=[path])
        if answer["ok"]:                        # tmp folders that do have one, as in some containers
            pytest.fail("this disk has a trash; choose another one for this test")
        assert answer["code"] == "refused" and answer["extra"]["reason"] == "no_trash" and "for good" in answer["msg"]
        assert os.path.exists(path)
    finally:
        os.unlink(path)


@scenario
async def test_empty(w, folder):
    for name in ("a", "b"):
        (folder / name).touch()
    await do(w, "files.trash", items=[str(folder / "a"), str(folder / "b")])
    await do(w, "files.trash_empty")
    assert (await do(w, "files.trash_list"))["rows"] == []


@scenario
async def test_only_what_lies_in_the_trash_is_brought_back(w, folder):
    for uri in ("file:///etc/passwd", "trash:///", "trash:///a/b", "trash:///a b", "--force", "trash:///a\nb"):
        assert (await refused(w, "files.restore", uris=[uri]))[0] == "bad_args", uri
    assert (await refused(w, "files.restore", uris=[]))[0] == "bad_args"
    assert (await refused(w, "files.restore", uris=["trash:///nothing"]))[0] == "failed"


def test_a_row_of_gio_is_read_in_either_order():
    line = "trash:///a\t5\t(regular)\t"
    path, date = "trash::orig-path=/home/x/a trash::deletion-date=z\\x0ab\\xc3\\xa4", "trash::deletion-date=2026-12-23T09:52:05"
    for more in (f"{path} {date}", f"{date} {path}"):
        row, = trash.read(line + more + "\n")
        assert (row["path"], row["deleted"]) == ("/home/x/a trash::deletion-date=z\nbä", "2026-12-23T09:52:05")
    assert trash.read("nonsense\nfile:///etc\t1\t(regular)\t\n") == []
