"""A zip on its way (contracts 8, `stream` with size null): pieces with their length, and an end that only a whole one
has, however it breaks off."""

import asyncio
import io
import threading
import zipfile

import pytest

from vpc.common import files
from vpc.common.protocol import VpcError
from vpc.tests.fixtures.rootlab import browser, lab, scenario, telegram  # noqa: F401
from vpc.tests.fixtures.rootparts import Wire  # noqa: F401


async def receive(reader) -> tuple[list[bytes], bytes, bool]:
    """(whole pieces, what came of a cut one, whether the end was there), as the agent reads them."""
    pieces = []
    while True:
        head = b""
        try:
            head = await reader.readexactly(4)
            size = int.from_bytes(head, "big")
            if not size:
                return pieces, await reader.read(), True
            pieces.append(await reader.readexactly(size))
        except asyncio.IncompleteReadError as error:
            return pieces, (head if len(head) == 4 else b"") + error.partial, False


async def download(it, phone, work, wire) -> None:
    """Opens a download whose bytes `work(write)` makes, as the verbs of the files area do."""

    async def stream(rctx, args, reader, writer):
        rctx.answer({"size": None})
        await rctx.pieces(writer, work)

    it.core.areas.streams["zip"] = stream
    token = it.core.context(it.core.sessions.get(phone.sid), "rfiles.download").ticket("zip", {})
    assert await wire.ask("stream", sid=phone.sid, token=token) == {"id": 1, "ok": True, "data": {"size": None}}


@scenario
async def test_a_whole_zip_arrives_with_its_end(lab, tmp_path):
    (tmp_path / "big").write_bytes(bytes(range(256)) * 12000)
    (tmp_path / "empty").touch()
    async with lab() as it, Wire(it) as wire:
        phone = await it.ready()
        await download(it, phone, lambda write: files.zip_to(write, [str(tmp_path)]), wire)
        pieces, rest, whole = await receive(wire.reader)
        assert whole and rest == b"" and all(pieces)  # an empty write is not mistaken for the end
        with zipfile.ZipFile(io.BytesIO(b"".join(pieces))) as archive:
            assert archive.testzip() is None and len(archive.namelist()) == 3


class Steps:
    """A zip that is made step by step, so that the test can cut it where it wants."""

    def __init__(self, *sizes: int):
        self.sizes, self.written, self.go, self.error = sizes, 0, threading.Event(), None

    def __call__(self, write):
        try:
            for size in self.sizes:
                write(b"z" * size)
                self.written += 1
            assert self.go.wait(20)
            write(b"after the cut")
        except Exception as error:
            self.error = error
            raise


@pytest.mark.parametrize("sizes, whole_ones", [((5, 32 << 20), 1), ((5, 6), 2)], ids=["in a piece", "between two"])
@scenario
async def test_cut_by_the_lock_it_has_no_end_and_the_work_stops(lab, sizes, whole_ones):
    async with lab() as it, Wire(it) as wire:
        phone, work = await it.ready(), Steps(*sizes)
        await download(it, phone, work, wire)
        if whole_ones == 2:
            await it.settle(lambda: work.written == 2)  # both are out, and nothing is on its way
        else:
            assert await wire.reader.readexactly(4 + 5 + 4 + 1000)  # he reads, and the big one is not all out
            assert work.written == 1
        await it.admin("lock_all", root=False)
        work.go.set()
        if whole_ones == 2:
            assert await receive(wire.reader) == ([b"zzzzz", b"zzzzzz"], b"", False)
        else:
            assert len(await wire.reader.read()) < (32 << 20) - 1000
        await it.settle(lambda: work.error)  # its thread does not go on writing for nobody


@pytest.mark.parametrize("error", [VpcError("failed", "GEHEIM"), OSError(5, "GEHEIM"), RuntimeError("GEHEIM")])
@scenario
async def test_a_zip_that_breaks_has_no_end_and_no_line_of_json(lab, error, capfd):
    def work(write):
        write(b"first")
        raise error

    async with lab() as it, Wire(it) as wire:
        await download(it, await it.ready(), work, wire)
        assert await receive(wire.reader) == ([b"first"], b"", False)
        assert "GEHEIM" not in capfd.readouterr().err
