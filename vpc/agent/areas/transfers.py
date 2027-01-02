"""What went through, in both directions (contracts 10.4, 22.1): the topic `transfers`, stopping one, clearing the list,
and how much room there is. The work is done by vpc/agent/transfer.py and the modules beside it."""

import asyncio
import os

import chatfiles  # the bot's own module, which lies beside the package vpc

from ...common.files.paths import absolute, errors
from ..context import Stream
from ..env import in_thread

TIDY, CHAT = 30, 5  # seconds between two looks: at what was left lying, at the book of the chat


class _Chat:
    """What went through the chat stands in the bot's book, which another program writes: read when it has changed."""

    def __init__(self):
        self.seen, self.rows = None, []

    def look(self) -> bool:
        """Whether there is something new."""
        try:
            found = os.stat(chatfiles.BOOK).st_mtime_ns
        except OSError:
            found = None
        if found == self.seen:
            return False
        self.seen, self.rows = found, chatfiles.went() if found else []
        return True


async def transfers(ctx, args, emit) -> None:
    """All rows at the beginning, and again when something has changed, at most once a second. {"live": true}: only what
    is under way, for the strip that stands on every page."""
    book, live, chat = ctx.app.transfers.book, args.get("live") is True, _Chat()
    while True:
        news = book.news
        if not live:
            await in_thread(chat.look)
        await emit({"rows": book.shown(chat.rows, live)})
        await asyncio.sleep(1)
        while not news.is_set():
            try:
                await asyncio.wait_for(news.wait(), None if live else CHAT)
            except asyncio.TimeoutError:
                if await in_thread(chat.look):
                    break


async def room(ctx, args) -> dict:
    def look() -> dict:
        with errors():
            found = os.statvfs(os.path.realpath(absolute(args["path"])))
        return {"free": found.f_bavail * found.f_frsize, "total": found.f_blocks * found.f_frsize}

    return await in_thread(look)


async def cancel(ctx, args) -> None:
    await ctx.app.transfers.cancel(args["id"], ctx.device, ctx.sid)


async def clear(ctx, args) -> None:
    await ctx.app.transfers.clear()


async def setup(app) -> None:
    async def tidy() -> None:
        while True:
            await app.transfers.tidy()
            await app.clock.sleep(TIDY)

    app.spawn(tidy())


async def teardown(app) -> None:
    await app.transfers.book.save()


HANDLERS = {"files.room": room, "transfers.cancel": cancel, "transfers.clear": clear}
TOPICS = {"transfers": Stream(transfers)}
