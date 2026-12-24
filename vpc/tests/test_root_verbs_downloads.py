"""rfiles.download over the connection of contracts 8."""

import asyncio
import grp
import io
import os
import pwd
import zipfile

import pytest

from vpc.tests.fixtures.rootlab import browser, lab, refused, scenario, telegram  # noqa: F401
from vpc.tests.fixtures.rootparts import Wire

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


async def fetch(it, phone, items) -> tuple[dict, dict, bytes]:
    """(answer of the action, first line of the stream, the bytes)."""
    answer = (await phone.act("rfiles.download", {"items": items}))["result"]
    async with Wire(it) as wire:
        first = await wire.ask("stream", sid=phone.sid, token=answer["token"])
        return answer, first, await asyncio.wait_for(wire.reader.read(), 20)


def unpacked(data: bytes) -> bytes:
    """The pieces of contracts 8 put together; the end has to be there."""
    out = b""
    while size := int.from_bytes(data[:4], "big"):
        out, data = out + data[4 : 4 + size], data[4 + size :]
    assert data == b"\0\0\0\0"
    return out


@scenario
async def test_one_file(lab, folder):
    async with lab() as it:
        phone, path = await it.ready(), folder / "sub" / "b.bin"
        (folder / "link").symlink_to(path)
        for item, name in ((path, "b.bin"), (folder / "link", "link")):
            answer, first, data = await fetch(it, phone, [str(item)])
            assert answer["name"] == name and first["data"] == {"size": 512000} and data == path.read_bytes()
        async with Wire(it) as wire:  # once
            again = await wire.ask("stream", sid=phone.sid, token=answer["token"])
            assert again["code"] == "not_found"


@scenario
async def test_a_folder_and_several_items_are_a_zip(lab, folder):
    async with lab() as it:
        phone = await it.ready()
        (folder.parent / "way").symlink_to(folder)
        for items, name in (([folder], "work.zip"), ([folder.parent / "way"], "way.zip")):
            answer, first, data = await fetch(it, phone, [str(item) for item in items])
            assert answer["name"] == name and first["data"] == {"size": None}
            with zipfile.ZipFile(io.BytesIO(unpacked(data))) as archive:
                assert archive.testzip() is None and "work/sub/b.bin" in archive.namelist()
        answer, _, data = await fetch(it, phone, [str(folder / "a.txt"), str(folder / "sub")])
        assert answer["name"] == "files.zip"
        with zipfile.ZipFile(io.BytesIO(unpacked(data))) as archive:
            assert archive.namelist() == ["a.txt", "sub/", "sub/b.bin"]


@scenario
async def test_downloads_that_are_refused(lab, folder):
    async with lab() as it:
        phone = await it.ready()
        os.mkfifo(folder / "pipe")
        for items, code in (
            ([], "bad_args"),
            ([str(folder / "gone")], "not_found"),
            ([str(folder / "a.txt"), str(folder / "gone")], "not_found"),
            ([str(folder / "pipe")], "refused"),
            (["/"], "refused"),
        ):
            await refused(phone.act("rfiles.download", {"items": items}), code)
        answer = (await phone.act("rfiles.download", {"items": [str(folder / "a.txt")]}))["result"]
        (folder / "a.txt").unlink()
        async with Wire(it) as wire:
            assert (await wire.ask("stream", sid=phone.sid, token=answer["token"]))["code"] == "not_found"


@scenario
async def test_the_lock_cuts_a_download(lab, folder):
    async with lab() as it:
        phone = await it.ready()
        with open(folder / "big", "wb") as file:
            file.truncate(200 << 20)
        answer = (await phone.act("rfiles.download", {"items": [str(folder / "big")]}))["result"]
        async with Wire(it) as wire:
            await wire.ask("stream", sid=phone.sid, token=answer["token"])
            await wire.reader.readexactly(1000)
            await it.admin("lock_all", root=False)
            assert len(await asyncio.wait_for(wire.reader.read(), 20)) < (200 << 20) - 1000
