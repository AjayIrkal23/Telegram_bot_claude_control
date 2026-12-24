"""rfiles.upload over the connection of contracts 8: cut, gone on with, a full disk, the lock."""

import asyncio
import grp
import hashlib
import os
import pwd
import threading

import pytest

from vpc.common.protocol import b64u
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


DATA = bytes(range(256)) * 4000


async def put(it, phone, folder, body=None, name="up.bin", **more) -> tuple[dict, dict]:
    """(answer of the action, last line of the stream)."""
    args = {"dir": str(folder), "name": name, "size": len(DATA), "mtime": 5, "overwrite": False, **more}
    answer = (await phone.act("rfiles.upload", args))["result"]
    async with Wire(it) as wire:
        first = await wire.ask("stream", sid=phone.sid, token=answer["token"])
        assert first["data"] == {"offset": answer["offset"]}
        wire.writer.write(DATA[answer["offset"] :] if body is None else body)
        wire.writer.write_eof()
        return answer, await wire.line()


@scenario
async def test_an_upload_that_is_cut_goes_on(lab, folder):
    async with lab() as it:
        phone = await it.ready()
        answer, last = await put(it, phone, folder, DATA[:300000])
        assert answer["offset"] == 0 and last == {"id": 1, "ok": True, "data": {"offset": 300000}}
        assert not (folder / "up.bin").exists()
        answer, last = await put(it, phone, folder)
        assert answer["offset"] == 300000 and last["data"] == {"saved": str(folder / "up.bin")}
        assert (folder / "up.bin").read_bytes() == DATA
        assert sorted(p.name for p in folder.iterdir()) == ["a.txt", "sub", "up.bin"]


@scenario
async def test_an_empty_file(lab, folder):
    async with lab() as it:
        _, last = await put(it, await it.ready(), folder, b"", name="empty", size=0)
        assert last["data"] == {"saved": str(folder / "empty")} and (folder / "empty").stat().st_size == 0


@scenario
async def test_asking_alone_leaves_nothing(lab, folder):
    async with lab() as it:
        args = {"dir": str(folder), "name": "x", "size": 9, "mtime": 5, "overwrite": False}
        await (await it.ready()).act("rfiles.upload", args)
        assert sorted(p.name for p in folder.iterdir()) == ["a.txt", "sub"]


@scenario
async def test_uploads_that_are_refused_at_once(lab, folder):
    async with lab() as it:
        phone = await it.ready()
        (folder / "link").symlink_to("/etc/passwd")
        args = {"dir": str(folder), "size": 5, "mtime": 5, "overwrite": False}
        for name, code in (("../x", "bad_args"), ("a/b", "bad_args"), ("..", "bad_args"), ("a.txt", "refused")):
            await refused(phone.act("rfiles.upload", {**args, "name": name}), code)
        await refused(phone.act("rfiles.upload", {**args, "name": "link", "overwrite": True}), "refused")
        await refused(phone.act("rfiles.upload", {**args, "name": "x", "size": 1 << 60}), "failed")
        assert sorted(p.name for p in folder.iterdir()) == ["a.txt", "link", "sub"]


@scenario
async def test_a_disk_that_gets_full(lab, folder, monkeypatch):
    real, left = os.pwrite, [100000]

    def pwrite(fd, data, offset):
        if left[0] <= 0:
            raise OSError(28, "No space left on device")
        done = real(fd, data[: left[0]], offset)
        left[0] -= done
        return done

    async with lab() as it:
        phone = await it.ready()
        monkeypatch.setattr(os, "pwrite", pwrite)
        _, last = await put(it, phone, folder)
        assert last == {
            "id": 1,
            "ok": False,
            "code": "failed",
            "msg": "The disk is full.",
            "extra": {"reason": "full"},
        }
        assert sorted(p.name for p in folder.iterdir()) == ["a.txt", "sub"]


@scenario
async def test_the_lock_during_a_write_waits_for_it_and_lets_the_file_go(lab, folder, monkeypatch):
    """A thread cannot be stopped. Its file is closed only after it, and the part can be gone on with."""
    begun, go, order = threading.Event(), threading.Event(), []
    real, close = rootfiles.files.Upload.write, rootfiles.files.Upload.close

    def write(self, data):
        begun.set()
        assert go.wait(20)
        real(self, data)
        order.append("written")

    def closed(self):
        if self.fd >= 0 and begun.is_set():
            order.append("closed")
        close(self)

    monkeypatch.setattr(rootfiles.files.Upload, "write", write)
    monkeypatch.setattr(rootfiles.files.Upload, "close", closed)
    async with lab() as it:
        phone = await it.ready()
        args = {"dir": str(folder), "name": "up.bin", "size": len(DATA), "mtime": 5, "overwrite": False}
        answer = (await phone.act("rfiles.upload", args))["result"]
        async with Wire(it) as wire:
            await wire.ask("stream", sid=phone.sid, token=answer["token"])
            wire.writer.write(DATA[:1000])
            await it.settle(begun.is_set)
            await it.admin("lock_all", root=False)
            await asyncio.sleep(0.1)
            assert order == []
            go.set()
            await it.settle(lambda: order == ["written", "closed"])
        await phone.unlock()
        assert (await phone.act("rfiles.upload", args))["result"]["offset"] == 1000


@scenario
async def test_the_lock_while_the_file_is_opened(lab, folder, monkeypatch):
    """The part must not stay locked by an upload that nobody holds any more."""
    go, made = threading.Event(), []
    real = rootfiles.files.Upload

    def slow(**args):
        assert go.wait(20)
        made.append(real(**args))
        return made[-1]

    monkeypatch.setattr(rootfiles.files, "Upload", slow)
    task = asyncio.ensure_future(
        rootfiles.receive(None, {"dir": str(folder), "name": "x", "size": 9, "mtime": 5}, None, None)
    )
    await asyncio.sleep(0.05)
    task.cancel()
    await asyncio.sleep(0.05)
    go.set()
    with pytest.raises(asyncio.CancelledError):
        await task
    assert made[0].fd == -1


@scenario
async def test_the_audit_log_has_no_content(lab, folder):
    async with lab() as it:
        phone = await it.ready()
        sha = hashlib.sha256(b"hello\n").hexdigest()
        await phone.act("rfiles.write", {"path": str(folder / "a.txt"), "text": "GEHEIM", "sha256": sha})
        (line,) = it.audit("act")
        assert line["detail"]["args"]["path"] == str(folder / "a.txt") and "GEHEIM" not in str(it.audit())
        await phone.act("rfiles.stat", {"path": str(folder / "a.txt")})
        assert len(it.audit("act")) == 1


@scenario
async def test_a_name_that_is_no_text(lab, folder):
    raw = os.fsencode(folder) + b"/\xff\xfe.txt"
    with open(raw, "wb") as file:
        file.write(b"odd")
    async with lab() as it:
        phone = await it.ready()
        seen = (await phone.act("rfiles.stat", {"path_b": b64u(raw)}))["result"]
        assert seen["path_b"] == b64u(raw)
        answer = (await phone.act("rfiles.download", {"items_b": [b64u(raw)]}))["result"]
        assert answer["name"] == "\ufffd\ufffd.txt"
        job_ = await phone.act("rfiles.copy", {"items_b": [b64u(raw)], "dest": str(folder / "sub"), "overwrite": False})
        assert (await job(it, job_["result"]))["state"] == "done"
        assert os.path.exists(os.fsencode(folder) + b"/sub/\xff\xfe.txt")
