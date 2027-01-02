"""What the tests that change something share: the way back, what a colleague would notice, and how long nobody has
touched the desk."""
import asyncio
import json
import os
from contextlib import contextmanager
from types import SimpleNamespace

import pytest
from aiohttp import WSMsgType

from vpc.tests.real import book

REST = 600                              # seconds without a touch before a test may move the pointer or blank a screen

alone = pytest.mark.skipif(os.environ.get("VPC_REAL_ALONE") != "1",
                           reason="colleagues would notice it: only with VPC_REAL_ALONE=1, when nobody else uses this PC")


class Browser:
    """Enough of a WebSocket for a socket of the agent: what it is sent is kept in `got`, what it says comes by `says`."""

    def __init__(self):
        self.got: asyncio.Queue = asyncio.Queue()
        self._said: asyncio.Queue = asyncio.Queue()

    async def send_str(self, text: str) -> None:
        self.got.put_nowait(json.loads(text))

    async def send_bytes(self, data: bytes) -> None:
        self.got.put_nowait(data)

    def says(self, data: str | bytes) -> None:
        kind = WSMsgType.BINARY if isinstance(data, bytes) else WSMsgType.TEXT
        self._said.put_nowait(SimpleNamespace(type=kind, data=data))

    def leaves(self) -> None:
        self._said.put_nowait(None)

    async def __aiter__(self):
        while (message := await self._said.get()) is not None:
            yield message


@contextmanager
def put_back(what: str, undo):
    """The change inside is taken back whatever happens, and the test says when that failed."""
    try:
        yield
    finally:
        try:
            undo()
        except Exception as error:
            raise AssertionError(f"{what} was NOT put back: {error}") from error


def do(pc, action: str, **args):
    """One action through the real handler; what worked counts as run on a real PC."""
    got = pc.run(pc.areas.handlers[action](pc.ctx, args), 60)
    book.note(action)
    return got


def done(pc, job: dict) -> dict:
    """The end of a job that an action has started."""
    async def wait():
        while (found := pc.ctx.app.jobs.all[job["job"]])["state"] == "running":
            await asyncio.sleep(0.2)
        return found
    found = pc.run(wait(), 120)
    assert found["state"] == "done", found["line"]
    return found


def idle(pc) -> float:
    """Seconds since somebody last touched the desk; skips where there is no desktop."""
    rc, out, _ = pc.run(pc.ctx.run(["busctl", "--user", "--json=short", "call", "org.gnome.Mutter.IdleMonitor",
                                    "/org/gnome/Mutter/IdleMonitor/Core", "org.gnome.Mutter.IdleMonitor",
                                    "GetIdletime"], env=pc.run(pc.ctx.env())))
    if rc != 0:
        pytest.skip("nobody is logged in to a desktop at this PC")
    return json.loads(out)["data"][0] / 1000


def left_alone(pc) -> None:
    """Skips unless a desktop is there and nobody has touched it for ten minutes."""
    rested = idle(pc)
    if rested < REST:
        pytest.skip(f"the desk was used {int(rested)} s ago; this needs {REST} s of rest")
