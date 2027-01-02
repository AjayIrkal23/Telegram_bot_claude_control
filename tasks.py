"""What runs beside the answer to a tap: a job that nothing waits for, and a job that the same tap twice does only once."""
from __future__ import annotations

import asyncio
from contextvars import ContextVar

TASKS: set[asyncio.Task] = set()     # not awaited when the bot stops
# set by the listener while it handles one update: the row of that update in the book ends only after these
COUNTING: ContextVar[list | None] = ContextVar("counting", default=None)


def background(job, counts: bool = False) -> None:
    """counts=True: this work is what the tap asked for. A stop that breaks it off is told (contracts 26.3)."""
    task = asyncio.create_task(job)
    TASKS.add(task)
    task.add_done_callback(TASKS.discard)
    if counts and (held := COUNTING.get()) is not None:
        held.append(task)


async def later(seconds: float, job) -> None:
    await asyncio.sleep(seconds)
    await job()


def once(running: dict, what: str, job) -> tuple[asyncio.Future, bool]:
    """The future of `job()` under the name `what`, and whether this call has started it: the same tap twice does it once."""
    if what in running:
        return running[what], False
    running[what] = asyncio.ensure_future(job())
    running[what].add_done_callback(lambda _: running.pop(what, None))
    return running[what], True
