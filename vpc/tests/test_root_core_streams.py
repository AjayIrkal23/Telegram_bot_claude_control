"""Root terminals and root files over a connection of their own."""

import asyncio

import pytest

from vpc.common.protocol import VpcError
from vpc.tests.fixtures.rootlab import browser, lab, scenario, telegram  # noqa: F401
from vpc.tests.fixtures.rootparts import Wire  # noqa: F401


def stream(it):
    """A root terminal and root files, in small."""

    async def term(rctx, args, reader, writer):
        rctx.answer({"cols": args["cols"], "id": args["id"]})
        while data := await reader.read(100):
            writer.write(data.upper())

    async def download(rctx, args, reader, writer):
        if args["how"] == "refused":
            raise VpcError("not_found", "It is not there any more.")
        rctx.answer({"size": None})
        writer.write(b"half")
        if args["how"] == "broken":
            await writer.drain()
            raise RuntimeError("boom")

    async def upload(rctx, args, reader, writer):
        rctx.answer({"offset": 0})
        body = await reader.read()
        if body == b"full":
            rctx.refuse(VpcError("failed", "The disk is full.", {"reason": "full"}))
        else:
            rctx.answer({"saved": body.decode()})

    it.core.areas.streams.update(term=term, download=download, upload=upload)
    return lambda phone, name, **args: it.core.context(it.core.sessions.get(phone.sid), "x").ticket(name, args)


@scenario
async def test_a_terminal_is_carried_once_and_ends_with_the_lock(lab):
    async with lab() as it:
        phone, other = await it.ready(), await it.ready("other")
        ticket = stream(it)
        attach = ticket(phone, "term", id="t1")
        async with Wire(it) as wire:
            assert (await wire.ask("term_attach", sid=other.sid, attach=attach, cols=80, rows=24))[
                "code"
            ] == "not_found"
        attach = ticket(phone, "term", id="t1")
        async with Wire(it) as wire:
            answer = await wire.ask("term_attach", sid=phone.sid, attach=attach, cols=80, rows=24)
            assert answer == {"id": 1, "ok": True, "data": {"cols": 80, "id": "t1"}}
            wire.writer.write(b"abc")
            assert await wire.reader.readexactly(3) == b"ABC"
            async with Wire(it) as second:
                assert (await second.ask("term_attach", sid=phone.sid, attach=attach, cols=80, rows=24))[
                    "code"
                ] == "not_found"
            await it.admin("lock_all", root=False)
            with pytest.raises((ConnectionError, asyncio.IncompleteReadError)):
                await asyncio.wait_for(wire.reader.readexactly(1), 5)
        async with Wire(it) as wire:
            await phone.unlock()
            attach = ticket(phone, "term", id="t1")
            it.pass_time(31)
            assert (await wire.ask("term_attach", sid=phone.sid, attach=attach, cols=80, rows=24))[
                "code"
            ] == "not_found"


@scenario
async def test_files_are_carried_and_errors_never_stand_in_them(lab):
    async with lab() as it:
        phone = await it.ready()
        ticket = stream(it)
        async with Wire(it) as wire:
            assert (await wire.ask("stream", sid=phone.sid, token=ticket(phone, "download", how="refused")))[
                "code"
            ] == "not_found"
        async with Wire(it) as wire:
            assert (await wire.ask("stream", sid=phone.sid, token=ticket(phone, "download", how="good")))["data"] == {
                "size": None
            }
            assert await wire.reader.read() == b"half"
        async with Wire(it) as wire:
            await wire.ask("stream", sid=phone.sid, token=ticket(phone, "download", how="broken"))
            assert await wire.reader.read() == b"half"  # and no line of JSON in the middle of a file
        for body, last in (
            (b"path", {"ok": True, "data": {"saved": "path"}}),
            (b"full", {"ok": False, "code": "failed", "msg": "The disk is full.", "extra": {"reason": "full"}}),
        ):
            async with Wire(it) as wire:
                assert (await wire.ask("stream", sid=phone.sid, token=ticket(phone, "upload")))["data"] == {"offset": 0}
                wire.writer.write(body)
                wire.writer.write_eof()
                assert await wire.line() == {"id": 1, **last}
        await phone.act("auth.lock")
        async with Wire(it) as wire:
            assert (await wire.ask("stream", sid=phone.sid, token="x"))["code"] == "locked"
