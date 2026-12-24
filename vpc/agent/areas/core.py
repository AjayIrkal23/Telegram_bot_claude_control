"""The core's own actions and topics: preferences, Keep and Undo, jobs, paired devices."""
import asyncio
import json

from ..context import Stream, Topic, VpcError

MOST = 200                              # preferences


async def set_pref(ctx, args):
    try:
        value = json.loads(args["value"])
    except ValueError:
        raise VpcError("bad_args", "value is no JSON.") from None
    if value is None:
        ctx.prefs.pop(args["key"], None)
    elif args["key"] not in ctx.prefs and len(ctx.prefs) >= MOST:
        raise VpcError("refused", "There are too many preferences already.")
    else:
        ctx.prefs[args["key"]] = value


async def keep(ctx, args):
    await ctx.app.changes.decide(ctx, args["id"], "keep")


async def undo(ctx, args):
    await ctx.app.changes.decide(ctx, args["id"], "undo")


async def cancel_job(ctx, args):
    ctx.app.jobs.cancel(args["id"])


async def devices(ctx, args):
    found = await ctx.app.root.call("admin", cmd="devices")
    return found | {"rows": [row | {"this": row["id"] == ctx.device} for row in found["rows"]]}


async def jobs(ctx, args, emit):
    while True:
        news = ctx.app.jobs.news
        await emit({"rows": ctx.app.jobs.rows()})
        await asyncio.sleep(1)                  # the rows of a search are many: once a second is enough
        await news.wait()


HANDLERS = {"vpc.prefs.set": set_pref, "change.keep": keep, "change.undo": undo, "job.cancel": cancel_job}
TOPICS = {"devices": Topic(5, devices, shared=False), "jobs": Stream(jobs)}
