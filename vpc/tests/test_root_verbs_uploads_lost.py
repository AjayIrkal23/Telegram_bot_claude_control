"""rfiles.upload when the line breaks: the file is saved and nobody hears it, or a part is left that nobody goes on with
(contracts 22.1)."""

import asyncio
import errno
import fcntl
import sys
import threading
import types

import pytest

from vpc.root.verbs import rootfiles, uploadnotes
from vpc.tests.fixtures.rootlab import browser, lab, refused, scenario, telegram  # noqa: F401
from vpc.tests.fixtures.rootparts import Wire
from vpc.tests.test_root_verbs_uploads import DATA, folder, put  # noqa: F401
from vpc.tests.test_root_verbs_uploads_held import args_of

PART = f".up.bin.{len(DATA)}-5.vpc-part"


def names(folder) -> list[str]:
    return sorted(path.name for path in folder.iterdir())


@pytest.mark.parametrize("overwrite", [False, True])
@scenario
async def test_who_did_not_hear_that_it_is_saved_hears_it_now(lab, folder, overwrite):
    """Else the page takes its own file for somebody else's, and sends all of it again as "up (2).bin"."""
    async with lab() as it:
        phone = await it.ready()
        await put(it, phone, folder, overwrite=overwrite)
        saved = (folder / "up.bin").stat()
        for _ in range(2):  # the second answer may get lost as well
            answer, last = await put(it, phone, folder, overwrite=overwrite)
            assert answer["offset"] == len(DATA) and last["data"] == {"saved": str(folder / "up.bin")}
        assert (folder / "up.bin").stat().st_ino == saved.st_ino and names(folder) == ["a.txt", "sub", "up.bin"]


@scenario
async def test_the_lock_while_it_is_saved(lab, folder, monkeypatch):
    """A large file takes seconds to reach the disk, and he locks the PC in that moment."""
    async with lab() as it:
        phone, real, begun, cut = await it.ready(), rootfiles.files.Upload.finish, [], threading.Event()

        def finish(there):
            begun.append(there)
            assert cut.wait(20)
            return real(there)

        monkeypatch.setattr(rootfiles.files.Upload, "finish", finish)
        answer = (await phone.act("rfiles.upload", args_of(folder)))["result"]
        async with Wire(it) as wire:
            await wire.ask("stream", sid=phone.sid, token=answer["token"])
            wire.writer.write(DATA)
            await it.settle(lambda: begun)
            await it.admin("lock_all", root=False)
            await asyncio.sleep(0.1)
            cut.set()
            await it.settle((folder / "up.bin").exists)
        await phone.unlock()
        _, last = await put(it, phone, folder)
        assert last["data"] == {"saved": str(folder / "up.bin")}


@scenario
async def test_what_is_there_now_is_not_what_he_sent(lab, folder):
    async with lab() as it:
        phone, other = await it.ready(), await it.ready("laptop", platform="tdesktop")
        await put(it, phone, folder)
        await refused(other.act("rfiles.upload", args_of(folder)), "refused")  # of another device: it never sent it
        answer = (await phone.act("rfiles.upload", args_of(folder)))["result"]
        (folder / "up.bin").write_bytes(b"x" * len(DATA))
        async with Wire(it) as wire:  # changed after the address was given out
            assert (await wire.ask("stream", sid=phone.sid, token=answer["token"]))["code"] == "refused"
        await refused(phone.act("rfiles.upload", args_of(folder)), "refused")
        (folder / "up.bin").unlink()
        assert (await phone.act("rfiles.upload", args_of(folder)))["result"]["offset"] == 0


@scenario
async def test_what_nobody_goes_on_with_is_gone_after_a_day(lab, folder):
    """Nobody else can remove it: the list of transfers belongs to the user's service, and the part to root."""
    async with lab() as it:
        phone = await it.ready()
        await put(it, phone, folder, DATA[:300000])
        it.pass_time(86000)
        await uploadnotes.sweep(it.core)
        assert PART in names(folder)
        it.pass_time(500)
        await uploadnotes.sweep(it.core)
        assert names(folder) == ["a.txt", "sub"]


@scenario
async def test_that_day_outlives_a_new_start_of_vpc_root(lab, folder, monkeypatch):
    monkeypatch.setattr(uploadnotes, "SOON", 0.05)
    async with lab() as it:
        await put(it, await it.ready(), folder, DATA[:300000])
        notes = it.folder / "state" / "uploads.json"
        await it.settle(lambda: notes.exists() and PART in notes.read_text())
        assert notes.stat().st_mode & 0o777 == 0o600
        await it.again()
        it.pass_time(90000)
        await uploadnotes.sweep(it.core)
        assert names(folder) == ["a.txt", "sub"]


@scenario
async def test_a_part_on_a_disk_without_locks_goes_too(lab, folder, monkeypatch):
    """Some network drives: the shared code uploads there without one, so the sweep must not wait for one."""
    def no_locks(*_):
        raise OSError(errno.ENOLCK, "no locks")
    disk = types.SimpleNamespace(flock=no_locks, LOCK_EX=fcntl.LOCK_EX, LOCK_NB=fcntl.LOCK_NB)
    for module in (uploadnotes, sys.modules[rootfiles.files.Upload.__module__]):
        monkeypatch.setattr(module, "fcntl", disk)
    async with lab() as it:
        await put(it, await it.ready(), folder, DATA[:1000])
        assert PART in names(folder)
        it.pass_time(90000)
        await uploadnotes.sweep(it.core)
        assert names(folder) == ["a.txt", "sub"]


@pytest.mark.parametrize("text", ["{", "[]", '{"parts": 5}', '{"parts": {"/x": "y"}}', '{"parts": {"FILE": 1}}'])
@scenario
async def test_notes_that_are_wrong_stop_nothing_and_cost_no_file(lab, folder, text):
    async with lab() as it:
        notes = it.folder / "state" / "uploads.json"
        notes.write_text(text.replace("FILE", str(folder / "a.txt")))
        notes.chmod(0o600)
        await it.again()
        it.pass_time(90000)
        await uploadnotes.sweep(it.core)
        _, last = await put(it, await it.ready(), folder)
        assert last["data"] == {"saved": str(folder / "up.bin")} and names(folder) == ["a.txt", "sub", "up.bin"]


@scenario
async def test_one_that_is_on_its_way_stays(lab, folder):
    async with lab() as it:
        phone = await it.ready()
        answer = (await phone.act("rfiles.upload", args_of(folder)))["result"]
        async with Wire(it) as wire:
            await wire.ask("stream", sid=phone.sid, token=answer["token"])
            wire.writer.write(DATA[:1000])
            await it.settle(lambda: (folder / PART).exists() and (folder / PART).stat().st_size == 1000)
            it.pass_time(90000)
            await uploadnotes.sweep(it.core)
            assert PART in names(folder)
            wire.writer.close()  # its day begins now, however long the body was on its way
            await it.settle(lambda: not rootfiles._coming)
        await uploadnotes.sweep(it.core)
        assert PART in names(folder)
        it.pass_time(80000)
        await phone.unlock()
        assert (await phone.act("rfiles.upload", args_of(folder)))["result"]["offset"] == 1000
        it.pass_time(80000)  # and again when the page asks where to go on: it is still at it
        await uploadnotes.sweep(it.core)
        assert PART in names(folder)
        it.pass_time(80000)
        await uploadnotes.sweep(it.core)
        assert names(folder) == ["a.txt", "sub"]
