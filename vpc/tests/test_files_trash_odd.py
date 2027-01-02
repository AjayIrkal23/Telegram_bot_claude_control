"""The trash where the plain way is wrong: what he may not look at, notes without a date, names that are too long, what cannot
be deleted, somebody else who empties it in the same moment."""
import asyncio
import os
import unittest.mock

from test_files_area import do, refused
from test_files_trash import scenario

from vpc.agent.files import trash
from vpc.tests.data.term_files.bus import private_desktop  # noqa: F401


def lies_there(folder, name: str, note: str | None) -> None:
    """In the trash, as another program or a damaged disk left it."""
    place = folder.parent / ".local/share/Trash"
    for part in ("files", "info"):
        (place / part).mkdir(parents=True, exist_ok=True)
    (place / "files" / name).write_text(name)
    if note is not None:
        (place / "info" / f"{name}.trashinfo").write_text(note)


@scenario
async def test_what_he_may_not_look_at_has_not_gone(w, folder):
    """`os.path.lexists` says no there, and the page heard that it was in the trash."""
    shut = folder / "shut"
    (shut / "in").mkdir(parents=True)
    (shut / "in/note").write_text("x")
    (folder / "good").touch()
    shut.chmod(0)
    try:
        answer = await w.b.req("files.trash", items=[str(shut / "in/note")])
        assert (answer.get("code"), answer.get("extra")) == ("refused", {"reason": "permission", "done": 0}), answer
        answer = await w.b.req("files.trash", items=[str(folder / "good"), str(shut / "in/note")])
        assert (answer.get("code"), answer.get("extra")) == ("refused", {"reason": "permission", "done": 1}), answer
    finally:
        shut.chmod(0o700)
    assert (shut / "in/note").read_text() == "x"


@scenario
async def test_several_that_are_all_gone(w, folder):
    items = [str(folder / "never"), str(folder / "neither")]
    assert await refused(w, "files.trash", items=items) == ("not_found", "gone")


@scenario
async def test_a_name_that_is_too_long_for_the_trash(w, folder):
    """The note beside it is called <name>.trashinfo, and a name holds 255 bytes. The page offers to delete it for good."""
    long = folder / ("ಕ" * 84)                              # 252 bytes
    long.write_text("x")
    answer = await w.b.req("files.trash", items=[str(long)])
    assert answer["code"] == "refused" and answer["extra"] == {"reason": "no_trash", "done": 0}, answer
    assert "too long" in answer["msg"] and "for good" in answer["msg"] and long.exists()


@scenario
async def test_notes_that_are_not_whole(w, folder):
    lies_there(folder, "Büro.txt", f"[Trash Info]\nPath={folder}/B%C3%BCro.txt\n")       # no date
    lies_there(folder, "Größe 1.txt", None)                                              # no note at all
    rows = {row["name"]: row for row in (await do(w, "files.trash_list"))["rows"]}
    assert {name: row["path"] for name, row in rows.items()} == {"Büro.txt": f"{folder}/Büro.txt", "Größe 1.txt": ""}
    assert await do(w, "files.restore", uris=[rows["Büro.txt"]["uri"]]) == {"done": 1}
    assert (folder / "Büro.txt").read_text() == "Büro.txt"
    answer = await w.b.req("files.restore", uris=[rows["Größe 1.txt"]["uri"]])
    assert answer["msg"] == "Its old place is not known."


@scenario
async def test_the_same_one_named_twice(w, folder):
    (folder / "a").write_text("x")
    await do(w, "files.trash", items=[str(folder / "a")])
    row, = (await do(w, "files.trash_list"))["rows"]
    assert await do(w, "files.restore", uris=[row["uri"]] * 2) == {"done": 1}


@scenario
async def test_it_was_emptied_while_it_came_back(w, folder):
    """girni empties the trash every ten minutes."""
    (folder / "a").write_text("x")
    await do(w, "files.trash", items=[str(folder / "a")])
    row, = (await do(w, "files.trash_list"))["rows"]
    real = trash._ready

    def too_late(place):
        os.unlink(folder.parent / ".local/share/Trash/files/a")
        return real(place)
    with unittest.mock.patch.object(trash, "_ready", too_late):
        answer = await w.b.req("files.restore", uris=[row["uri"]])
    assert answer["msg"] == "It does not lie in the trash any more." and answer["extra"] == {"reason": "gone", "done": 0}


@scenario
async def test_away_back_and_away_again(w, folder):
    """GNOME's service then left it out of its list for good, and emptying the trash left it on the disk."""
    note = folder / "note"
    note.write_text("x")
    for _ in range(2):
        await do(w, "files.trash", items=[str(note)])
        row, = (await do(w, "files.trash_list"))["rows"]
        await do(w, "files.restore", uris=[row["uri"]])
    await do(w, "files.trash", items=[str(note)])
    assert [row["name"] for row in (await do(w, "files.trash_list"))["rows"]] == ["note"]
    await do(w, "files.trash_empty")
    assert os.listdir(folder.parent / ".local/share/Trash/files") == []


@scenario
async def test_throwing_away_and_bringing_back_at_once(w, folder):
    names = [f"f{n}" for n in range(9)]
    for name in names:
        (folder / name).write_text(name)
    items = [str(folder / name) for name in names]
    for _ in range(4):
        await asyncio.gather(trash.trash(w.app.ctx, {"items": items[:6]}), trash.restore(w.app.ctx, {"uris": ["trash:///f1"]}),
                             trash.trash(w.app.ctx, {"items": items[3:]}), return_exceptions=True)
        rows = (await do(w, "files.trash_list"))["rows"]
        assert sorted([row["name"] for row in rows] + os.listdir(folder)) == names
        await do(w, "files.restore", uris=[row["uri"] for row in rows])


@scenario
async def test_a_trash_that_does_not_answer_is_not_empty(w, folder):
    """Without the session bus `gio trash --empty` ends well and does nothing."""
    (folder / "a").touch()
    await do(w, "files.trash", items=[str(folder / "a")])
    bus, w.app.config["env"] = w.app.config["env"], w.app.config["env"] | {"DBUS_SESSION_BUS_ADDRESS": "unix:path=/nonexistent"}
    for act, args in (("files.trash_empty", {}), ("files.trash_list", {}), ("files.restore", {"uris": ["trash:///a"]})):
        answer = await w.b.req(act, **args)
        assert answer.get("code") == "failed" and answer["msg"].startswith("The trash does not answer"), (act, answer)
    (folder / "b").touch()
    assert await do(w, "files.trash", items=[str(folder / "b")]) == {"done": 1}     # needs no bus
    w.app.config["env"] = bus
    assert len((await do(w, "files.trash_list"))["rows"]) == 2


@scenario
async def test_what_stays_in_the_trash_is_said(w, folder):
    """`gio trash --empty` says that all went well."""
    for name in ("a", "b"):
        (folder / name).touch()
    await do(w, "files.trash", items=[str(folder / "a"), str(folder / "b")])
    files = folder.parent / ".local/share/Trash/files"
    files.chmod(0o500)
    try:
        answer = await w.b.req("files.trash_empty")
        assert (answer.get("code"), answer.get("extra")) == ("failed", {"left": 2}) and "2 " in answer["msg"], answer
    finally:
        files.chmod(0o700)
    await do(w, "files.trash_empty")
    assert (await do(w, "files.trash_list"))["rows"] == []
