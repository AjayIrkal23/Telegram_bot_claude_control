"""One open page in a test: the stream of the topic `displays` as the agent runs it, and a write as at the PC."""
import asyncio
import contextlib

import pytest

from vpc.agent.context import Ctx
from vpc.agent.desktop import follow, gs, topic

MUTTER = ("org.gnome.Mutter.DisplayConfig", "/org/gnome/Mutter/DisplayConfig", "org.gnome.Mutter.DisplayConfig",
          "MonitorsChanged")


class Page:
    def __init__(self, desk, panel, unlocked=True):
        self.events: asyncio.Queue = asyncio.Queue()
        self.app = desk.ctx.app
        ctx, args = Ctx(self.app, unlocked=unlocked), {"panel": panel} if panel else {}
        self.task = asyncio.ensure_future(topic.watch(ctx, args, self.events.put))

    async def event(self, seconds: float = 8) -> dict:
        next_ = asyncio.ensure_future(self.events.get())
        done, _ = await asyncio.wait({next_, self.task}, timeout=seconds, return_when=asyncio.FIRST_COMPLETED)
        if next_ not in done:
            next_.cancel()
            if self.task.done():
                self.task.result()
            raise AssertionError("nothing came")
        return next_.result()

    async def quiet(self, seconds: float = 1.5):
        with pytest.raises(AssertionError, match="nothing came"):
            await self.event(seconds)

    async def close(self):
        listener = follow.of(self.app)
        proc = listener.proc
        self.task.cancel()
        with contextlib.suppress(asyncio.CancelledError):
            await self.task
        if proc and not listener.viewers:           # the last one: the helper ends before the test's loop does
            await gone(proc)


async def write(desk, schema, name, value, path=None):
    done, = await gs.batch(desk.ctx, [{"op": "write", "schema": schema, "key": name, "value": value,
                                       **({"path": path} if path else {})}])
    assert done["ok"], done


async def gone(proc, seconds: float = 5) -> bool:
    with contextlib.suppress(asyncio.TimeoutError):
        await asyncio.wait_for(proc.wait(), seconds)
    return proc.returncode is not None
