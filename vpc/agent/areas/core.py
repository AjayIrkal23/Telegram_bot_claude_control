"""The core's own actions and topics: preferences, Keep and Undo, jobs, paired devices."""
import asyncio
import json

from ..context import Stream, Topic, VpcError
from ..outbox import MESSAGE, dump

MOST = 200                              # preferences


def _shallow(value, left: int = 20) -> bool:
    if not isinstance(value, (dict, list)):
        return True
    return left > 0 and all(_shallow(one, left - 1) for one in (value.values() if isinstance(value, dict) else value))


async def set_pref(ctx, args):
    # What is kept here goes out with every login: one value that cannot be sent would keep every device out.
    try:
        value = json.loads(args["value"])
        if not _shallow(value):
            raise ValueError("nested too deeply")
        dump(value)                             # NaN and Infinity are no JSON
    except (ValueError, RecursionError):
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


def _fitting(found: list[dict]) -> list[dict]:
    """The jobs, newest first, with as many rows as one message holds. Longer, the whole list would not come at all."""
    left, fitting = MESSAGE - 256 * 1024, []            # the rest is for their titles and lines
    for job in found:
        rows = []
        for row in job.get("rows") or []:
            try:
                left -= len(dump(row)) + 1
            except (TypeError, ValueError):             # no browser could read it
                continue
            if left < 0:
                break
            rows.append(row)
        fitting.append(job | {"rows": rows})
    return fitting


async def jobs(ctx, args, emit):
    while True:
        news = ctx.app.jobs.news
        await emit({"rows": _fitting(ctx.app.jobs.rows())})
        await asyncio.sleep(1)                  # the rows of a search are many: once a second is enough
        await news.wait()


HANDLERS = {"vpc.prefs.set": set_pref, "change.keep": keep, "change.undo": undo, "job.cancel": cancel_job}
TOPICS = {"devices": Topic(5, devices, shared=False), "jobs": Stream(jobs)}
