"""rfiles.download over the connection of contracts 8."""

import asyncio
import grp
import io
import os
import pwd
import threading
import zipfile
from types import SimpleNamespace

import pytest

from vpc.common import files
from vpc.root.verbs import rootfiles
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
        assert answer["name"] == "work.zip"  # named as files.download names it: after the folder they lie in
        with zipfile.ZipFile(io.BytesIO(unpacked(data))) as archive:
            # in the order of the folder on its disk, which each file system has its own way
            assert sorted(archive.namelist()) == ["a.txt", "sub/", "sub/b.bin"]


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
            ([str(folder / "a.txt"), "//"], "refused"),  # at once, not as a download that breaks off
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


@scenario
async def test_the_idle_lock_lets_a_running_download_finish(lab, folder):
    """Contracts 29 (8, 15): nobody asked for that lock. An address that was not used yet dies with it all the same
    (test_root_verbs_uploads_idle.py)."""
    async with lab() as it:
        phone = await it.ready()
        with open(folder / "big", "wb") as file:
            file.truncate(64 << 20)
        answer = (await phone.act("rfiles.download", {"items": [str(folder / "big")]}))["result"]
        async with Wire(it) as wire:
            await wire.ask("stream", sid=phone.sid, token=answer["token"])
            start = await wire.reader.readexactly(1000)
            it.pass_time(it.core.config.switches["idle_minutes"] * 60 + 5)
            await it.settle(lambda: any(event["event"] == "locked" for event in it.events))
            assert len(start + await asyncio.wait_for(wire.reader.read(), 20)) == 64 << 20


@scenario
async def test_a_download_ends_when_the_browser_may_not_even_look_any_more(lab, folder):
    """Its login ran out in the same moment as the unlock (25.2): that is more than the idle lock."""
    async with lab() as it:
        phone = await it.ready()
        with open(folder / "big", "wb") as file:
            file.truncate(64 << 20)
        answer = (await phone.act("rfiles.download", {"items": [str(folder / "big")]}))["result"]
        async with Wire(it) as wire:
            await wire.ask("stream", sid=phone.sid, token=answer["token"])
            start = await wire.reader.readexactly(1000)
            it.core.sessions._login_over = lambda device: True
            it.pass_time(it.core.config.switches["idle_minutes"] * 60 + 5)
            await it.settle(lambda: any(event.get("reason") == "login" for event in it.events))
            assert len(start + await asyncio.wait_for(wire.reader.read(), 20)) < 64 << 20


@scenario
async def test_downloads_that_nobody_reads_hold_up_nothing_else(lab, folder):
    """A phone in a tunnel takes no more bytes. Each such download waits in a thread, and there are few of those that
    everything else runs in: eight on a PC with four processor threads."""
    async with lab() as it:
        phone, wires = await it.ready(), []
        with open(folder / "big", "wb") as file:
            file.truncate(200 << 20)
        try:
            for _ in range(36):
                answer = (await phone.act("rfiles.download", {"items": [str(folder / "big")]}))["result"]
                wires.append(await Wire(it).__aenter__())
                await wires[-1].ask("stream", sid=phone.sid, token=answer["token"])
            assert (await asyncio.wait_for(it.verb("rfiles.stat", {"path": str(folder)}), 10))["name"] == "work"
        finally:
            for wire in wires:
                wire.writer.transport.abort()


@scenario
async def test_a_file_of_the_system_says_no_size_and_comes_whole_all_the_same(lab):
    async with lab() as it:
        with open("/proc/version", "rb") as file:
            text = file.read()
        answer, first, data = await fetch(it, await it.ready(), ["/proc/version"])
        assert answer["name"] == "version" and first["data"] == {"size": len(text)} and data == text


@scenario
async def test_one_of_sys_says_4096_and_holds_less(lab):
    async with lab() as it:
        with open("/sys/class/net/lo/mtu", "rb") as file:
            text = file.read()
        _, first, data = await fetch(it, await it.ready(), ["/sys/class/net/lo/mtu"])
        assert first["data"] == {"size": len(text)} and data == text


@scenario
async def test_an_empty_file_is_still_an_empty_download(lab, folder):
    async with lab() as it:
        (folder / "none").write_bytes(b"")
        _, first, data = await fetch(it, await it.ready(), [str(folder / "none")])
        assert first["data"] == {"size": 0} and data == b""


def test_a_file_that_nobody_reads_does_not_keep_the_service_from_ending(folder, monkeypatch):
    """As with a zip (test_root_core_breaks.py): the thread waited for a loop that had ended."""
    ended, loop, real = threading.Event(), asyncio.new_event_loop(), files.file_to

    def file_to(*args):
        try:
            real(*args)
        finally:
            ended.set()

    class Stalled:
        def write(self, data):
            pass

        async def drain(self):
            await asyncio.Event().wait()

    async def begin():
        rctx = SimpleNamespace(answer=lambda data: None)
        begin.task = asyncio.ensure_future(rootfiles.send(rctx, {"items": [str(folder / "a.txt")]}, None, Stalled()))
        await asyncio.sleep(0.2)

    monkeypatch.setattr(files, "file_to", file_to)
    loop.run_until_complete(begin())
    begin.task.cancel()
    loop.run_until_complete(asyncio.sleep(0))
    loop.close()
    assert ended.wait(5)
