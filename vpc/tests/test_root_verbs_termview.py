"""The connection that shows a root terminal (contracts 8 and 13)."""

import asyncio
import struct

import pytest

from vpc.root.verbs import termview
from vpc.tests.data.root_verbs.terminals import SIZE, View, attached, new, shows, text, types, world  # noqa: F401
from vpc.tests.fixtures.rootlab import browser, lab, refused, scenario, telegram  # noqa: F401
from vpc.tests.fixtures.rootparts import Wire


@scenario
async def test_keys_go_in_and_the_screen_comes_out(world, tmp_path):
    async with world() as it, Wire(it) as wire:
        phone, term = await it.ready(), await new(it, tmp_path, title="build")
        view = await attached(it, phone, term, wire)
        await view.until(lambda: view.said)
        assert view.said[0] == {
            "t": "state",
            "alternate_on": False,
            "mouse": False,
            "command": "bash",
            "folder": str(tmp_path),
            "dead": False,
            "status": None,
        }
        assert (await it.op("read", what="terms"))[0]["viewers"] == 1
        view.key(b"echo $((6*7))\r")
        await view.until(lambda: b"42" in view.out)
        view.say(t="resize", cols=77, rows=20)
        view.key(b"tput cols\r")
        await view.until(lambda: b"77" in view.out)
        view.key(b"cd /; exec sleep 300\r")
        await view.until(lambda: view.said[-1]["command"] == "sleep" and view.said[-1]["folder"] == "/")


@scenario
async def test_an_end_with_an_error_stays_readable(world, tmp_path):
    async with world() as it, Wire(it) as wire:
        phone, term = await it.ready(), await new(it, tmp_path, title="build")
        view = await attached(it, phone, term, wire)
        view.key(b"exit 3\r")
        await view.until(lambda: view.said and view.said[-1]["t"] == "exit")
        assert view.said[-1] == {"t": "exit", "status": 3} and view.said[-2]["dead"] is True
        (row,) = await it.op("read", what="terms")
        assert row["dead"] is True and row["status"] == 3
        await termview.sweep(it.core)
        assert len(await it.op("read", what="terms")) == 1


@scenario
async def test_a_good_end_closes_it(world, tmp_path):
    async with world() as it, Wire(it) as wire:
        phone, term = await it.ready(), await new(it, tmp_path, title="build")
        view = await attached(it, phone, term, wire)
        view.key(b"exit\r")
        await view.until(lambda: view.said and view.said[-1]["t"] == "exit")
        assert view.said[-1]["status"] == 0
        with pytest.raises((ConnectionError, asyncio.IncompleteReadError)):
            await view.until(lambda: False)
        assert await it.op("read", what="terms") == []


@scenario
async def test_a_good_end_is_told_once_also_when_the_scope_is_slow(world, tmp_path, monkeypatch):
    async with world() as it, Wire(it) as wire:
        phone, term = await it.ready(), await new(it, tmp_path, title="build")
        view = await attached(it, phone, term, wire)
        stopped = []

        async def slow(argv, *more, **given):
            await asyncio.sleep(0.5)
            stopped.append(argv)
            return 0, "", ""

        monkeypatch.setattr(it.core, "run", slow)
        view.key(b"exit\r")
        with pytest.raises((ConnectionError, asyncio.IncompleteReadError)):
            await view.until(lambda: False)
        assert [message["status"] for message in view.said if message["t"] == "exit"] == [0]
        await it.settle(lambda: stopped == [["systemctl", "stop", f"vpcterm-{term}.scope"]])


@scenario
async def test_closed_by_another_device(world, tmp_path):
    async with world() as it, Wire(it) as wire:
        phone, term = await it.ready(), await new(it, tmp_path, title="build")
        view = await attached(it, phone, term, wire)
        await view.until(lambda: view.said)
        await it.verb("term.root.close", {"id": term, "everything": False})
        await view.until(lambda: view.said[-1]["t"] == "exit")
        assert view.said[-1] == {"t": "exit", "status": None}


@scenario
async def test_the_lock_ends_the_view_and_not_the_terminal(world, tmp_path):
    async with world() as it, Wire(it) as wire:
        phone, term = await it.ready(), await new(it, tmp_path, title="build")
        view = await attached(it, phone, term, wire)
        await view.until(lambda: view.said)
        await it.admin("lock_all", root=False)
        with pytest.raises((ConnectionError, asyncio.IncompleteReadError)):
            await view.until(lambda: False)
        for _ in range(50):
            (row,) = await it.op("read", what="terms")
            if not row["viewers"]:
                break
            await asyncio.sleep(0.1)
        assert row["id"] == term and row["viewers"] == 0 and not row["dead"]
        await refused(phone.act("term.root.attach", {"id": term, **SIZE}), "locked")


@scenario
async def test_what_cannot_be_shown_is_refused(world, tmp_path, monkeypatch):
    """No pty is left, or no process: the app hears that, and not a connection that ends without a word."""
    async with world() as it, Wire(it) as wire:
        phone, term = await it.ready(), await new(it, tmp_path)

        def none(*_):
            raise OSError(28, "No space left on device")

        monkeypatch.setattr("vpc.common.ptybridge.pty.openpty", none)
        ticket = (await phone.act("term.root.attach", {"id": term, **SIZE}))["result"]["attach"]
        answer = await wire.ask("term_attach", sid=phone.sid, attach=ticket, **SIZE)
        assert answer["ok"] is False and answer["code"] == "failed"
        assert [row["id"] for row in await it.op("read", what="terms")] == [term]


@pytest.mark.parametrize(
    "bad",
    [
        struct.pack(">BI", 0, 64 * 1024 + 1),
        struct.pack(">BI", 1, 2) + b"[]",
        struct.pack(">BI", 1, 3) + b"{x}",
        struct.pack(">BI", 1, 14) + b'{"t":"resize"}',
        struct.pack(">BI", 7, 2) + b"xx",
    ],
)
@scenario
async def test_what_is_no_frame_ends_the_connection_only(world, tmp_path, bad):
    async with world() as it, Wire(it) as wire:
        phone, term = await it.ready(), await new(it, tmp_path, title="build")
        view = await attached(it, phone, term, wire)
        await view.until(lambda: view.said)
        wire.writer.write(bad)
        with pytest.raises((ConnectionError, asyncio.IncompleteReadError)):
            await view.until(lambda: False)
        assert [row["id"] for row in await it.op("read", what="terms")] == [term]
