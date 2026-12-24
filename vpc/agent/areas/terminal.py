"""Terminals of the user (contracts 10.3, 10.4, 13) and sessions of Claude as terminals (21). The work stands in
vpc/agent/term; root terminals are vpc-root's, and the agent core carries their bytes."""
import os
import weakref

from ...common.protocol import VpcError
from ..context import Topic
from ..env import in_thread
from ..term import claude, folders, idle, view
from ..term.terminals import Terminals

_all: weakref.WeakKeyDictionary = weakref.WeakKeyDictionary()           # app -> Terminals


def of(app) -> Terminals:
    if app not in _all:
        _all[app] = Terminals(app.state_dir)
    return _all[app]


def _is_claude(term: str) -> bool:
    return term.startswith("c")


async def _find(ctx, term: str) -> tuple:
    """(its tmux server, its name there, the row)"""
    if _is_claude(term):
        row = await claude.find(term)
        return claude.server(), row["name"], row
    row = await of(ctx.app).find(term)
    return of(ctx.app).tmux, term, row


async def new(ctx, args):
    folder = args.get("folder") or os.path.expanduser("~")
    try:
        desktop = await ctx.env()
    except VpcError:                            # nobody can say what the desktop has: a terminal does without it
        desktop = {}
    term = await of(ctx.app).new(folder, args.get("title"), args["cols"], args["rows"], desktop)
    await in_thread(folders.remember, ctx.app.state_dir, folder)
    return {"id": term}


async def attach(ctx, args):
    await _find(ctx, args["id"])
    return {"ticket": ctx.ticket("term", args)}


async def history(ctx, args):
    tmux, name, _ = await _find(ctx, args["id"])
    return {"text": await tmux.history(name, args["lines"])}


async def paste(ctx, args):
    tmux, name, row = await _find(ctx, args["id"])
    if row["dead"]:
        raise VpcError("refused", "It has ended, nothing reads what you paste.")
    await tmux.paste(name, args["text"])


def _own(args) -> str:
    if _is_claude(args["id"]):
        raise VpcError("refused", "Stop it on the page Claude.")
    return args["id"]


async def rename(ctx, args):
    await of(ctx.app).rename(_own(args), args["title"])


async def close(ctx, args):
    term = _own(args)
    await of(ctx.app).find(term)
    await of(ctx.app).end(term, args["everything"])


async def places(ctx, args):
    return await in_thread(folders.folders, ctx.app.state_dir, ctx.config.get("projects_roots") or [])


async def serve(ctx, ws, params):
    term = params["id"]
    place = view.Claude(term) if _is_claude(term) else view.Own(of(ctx.app), term)
    await view.serve(ctx, ws, place, params["cols"], params["rows"])


async def terms(ctx, args):
    """Those of the user and those of root in one list. Without vpc-root there are none of root."""
    names = ("id", "title", "root", "folder", "command", "created", "dead", "status", "viewers")
    own = [{name: row[name] for name in names} for row in await of(ctx.app).glance()]
    try:
        roots = await ctx.root.read("terms") or []
    except VpcError:
        roots = []
    return {"rows": sorted([*own, *roots], key=lambda row: (row["created"], row["id"]))}


HANDLERS = {"term.folders": places, "term.new": new, "term.attach": attach, "term.history": history, "term.paste": paste,
            "term.rename": rename, "term.close": close}
TOPICS = {"terms": Topic(2, terms)}
SOCKETS = {"term": serve}


async def setup(app) -> None:
    app.spawn(idle.always(app, of(app)))
