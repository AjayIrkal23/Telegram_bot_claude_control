"""The editor and what it knows of a project (contracts 23), all of it as the user. What is done stands in vpc/agent/code; it
blocks, so it runs in threads, and the search in a process of its own."""
from ...common.protocol import VpcError
from ..code import diff, names, search, status, text, watch
from ..code.git import environment
from ..context import Topic
from ..env import in_thread


def _roots(ctx) -> list[str]:
    return ctx.config.get("projects_roots") or []


async def open_text(ctx, args):
    return await in_thread(text.open_text, args["path"], _roots(ctx))


async def save(ctx, args):
    return await in_thread(text.save, args["path"], args["text"], args["sha256"])


async def all_names(ctx, args):
    return await in_thread(names.names, args["root"])


async def look(ctx, args):
    argv, parse = await in_thread(lambda: search.command(**args))
    return {"job": ctx.jobs.command(f"Search for {args['q'][:60]}", argv, parse, environment(args["root"]))["id"]}


async def changes(ctx, args):
    return await in_thread(diff.diff, args["path"], args["base"], _roots(ctx))


async def watched(ctx, args):
    return await in_thread(watch.rows, args.get("paths"))


async def git(ctx, args):
    path = args.get("path")
    if not isinstance(path, str):
        raise VpcError("bad_args", "path: a folder of a project")
    return await in_thread(status.topic, path, _roots(ctx))


HANDLERS = {"code.open": open_text, "code.save": save, "code.names": all_names, "code.search": look, "code.diff": changes}
TOPICS = {"code_files": Topic(3, watched), "git": Topic(5, git)}
