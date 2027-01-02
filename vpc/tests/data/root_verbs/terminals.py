"""What the tests of root terminals share: a real tmux of the test's own, and the app's side of a connection."""

import asyncio
import json
import os
import struct
import subprocess

import pytest

from vpc.root.verbs import terminals

SIZE = {"cols": 100, "rows": 30}


@pytest.fixture
def world(lab):
    """lab() whose tmux server is ended afterwards."""
    made = []

    def make(**given):
        made.append(lab(**given))
        return made[-1]

    yield make
    for it in made:
        socket = f"{it.folder}/state/term.sock"
        if os.path.exists(socket):
            subprocess.run(["/usr/bin/tmux", "-S", socket, "kill-server"], capture_output=True, timeout=10)


async def text(it, term) -> str:
    return (await it.verb("term.root.history", {"id": term, "lines": 1000}))["text"]


async def shows(it, term, wanted, seconds=8) -> None:
    for _ in range(int(seconds / 0.1)):
        if wanted in await text(it, term):
            return
        await asyncio.sleep(0.1)
    raise AssertionError(f"{wanted!r} not in {await text(it, term)!r}")


async def types(it, term, line) -> None:
    """A line and Enter, as the app does it: the paste, and the key over the connection."""
    await it.verb("term.root.paste", {"id": term, "text": line})
    await terminals.tmux(it.core, "send-keys", "-t", f"={term}:", "Enter")


async def runs(it, term, name, seconds=8) -> None:
    """Until `name` is the program in front: what is typed earlier may be taken by the shell, or lost at its start."""
    for _ in range(int(seconds / 0.05)):
        if any(row["id"] == term and row["command"] == name for row in await it.op("read", what="terms")):
            return
        await asyncio.sleep(0.05)
    raise AssertionError(f"{name} does not run in {term}")


async def ended(it, term, seconds=8) -> dict:
    """The row of a terminal at the first look that finds its program ended."""
    for _ in range(int(seconds / 0.05)):
        row = next(row for row in await it.op("read", what="terms") if row["id"] == term)
        if row["dead"]:
            return row
        await asyncio.sleep(0.05)
    raise AssertionError(f"{term} has not ended")


async def new(it, folder, **more) -> str:
    answer = await it.verb("term.root.new", {"folder": str(folder), **SIZE, **more})
    assert set(answer) == {"id"}
    return answer["id"]


class View:
    """The app's side of a terminal: frames both ways."""

    def __init__(self, wire):
        self.wire, self.out, self.said = wire, b"", []

    def key(self, data: bytes, kind: int = 0) -> None:
        self.wire.writer.write(struct.pack(">BI", kind, len(data)) + data)

    def say(self, **message) -> None:
        self.key(json.dumps(message).encode(), 1)

    async def frame(self) -> None:
        kind, length = struct.unpack(">BI", await self.wire.reader.readexactly(5))
        data = await self.wire.reader.readexactly(length)
        assert length <= 64 * 1024
        if kind == 0:
            self.out += data
            self.say(t="ack", n=len(self.out))
        else:
            self.said.append(json.loads(data))

    async def until(self, passed, seconds=10) -> None:
        async def work():
            while not passed():
                await self.frame()

        await asyncio.wait_for(work(), seconds)


async def attached(it, phone, term, wire, **more) -> View:
    ticket = (await phone.act("term.root.attach", {"id": term, **SIZE}))["result"]["attach"]
    answer = await wire.ask("term_attach", sid=phone.sid, attach=ticket, **{**SIZE, **more})
    assert answer["data"] == {"id": term, "title": "build"}
    return View(wire)
