"""A topic that the contracts send "on change" (10.4): while somebody watches, the PC looks every `every` seconds and
answers only when what it reads has become another thing."""
import asyncio
import weakref

STILL = 15                      # seconds after which it answers anyway, well below what one reading may take


def on_change(read, every: float):
    told = weakref.WeakKeyDictionary()          # the ctx of a watched topic -> what its browsers have

    async def watch(ctx, args: dict):
        if ctx is getattr(ctx.app, "ctx", None):        # one reading for the chat
            return await read(ctx, args)
        loop = asyncio.get_running_loop()
        until = loop.time() + STILL
        while True:
            try:
                data = await read(ctx, args)
            except BaseException:
                told.pop(ctx, None)             # the page shows an error: the next good reading goes out at once
                raise
            if ctx not in told or told[ctx] != data or loop.time() >= until:
                told[ctx] = data
                return data
            await asyncio.sleep(every)
    return watch
