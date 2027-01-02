"""The projects of this PC and the sessions of Claude in them. The app says the name of a project or the key of a session, never
a path, and both are looked up again on every tap. What is there is always read from tmux through the bot's functions, so the
app and the chat show the same."""
import re
import weakref

from ...common.files.paths import shown
from ..context import VpcError
from ..term.claude import key as mark
from .bot import call

OPENS, STOPS, READS = 60, 120, 60       # seconds; the transcripts of a large project are read whole for their titles
TITLE = 200
HALF = re.compile("[\ud800-\udfff]")    # half a character: Claude cuts a title without looking, also through an emoji
GONE = "This session has ended."
FAILED = {"exited": "Claude ended while it was starting.", "stopped": "It was stopped while it was starting."}


class _Work:
    """What runs for one agent, so that a second tap finds it."""

    def __init__(self):
        self.jobs: dict[tuple, dict] = {}
        self.chats: dict[str, set[str]] = {}    # folder -> the past chats that this PC has listed for it


_work: weakref.WeakKeyDictionary = weakref.WeakKeyDictionary()                  # app -> _Work


def _of(ctx) -> _Work:
    return _work.setdefault(ctx.app, _Work())


def _join(ctx, what: tuple, title: str, work) -> dict:
    """The job that does `what` already, or a new one. Nothing is awaited in here, so two taps at once are one job."""
    jobs = _of(ctx).jobs = {key: job for key, job in _of(ctx).jobs.items() if job["state"] == "running"}
    if what not in jobs:
        jobs[what] = ctx.jobs.start(title, work)
    return {"job": jobs[what]["id"]}


def _row(session: dict) -> dict:
    return {"key": mark(session["name"]), "label": shown(session["label"]), "folder": shown(session["folder"]),
            "dead": session["dead"], "stopping": session["stopping"], "since": session["since"], "url": session["url"]}


def _whole(session: dict) -> dict:
    return _row(session) | {"tail": session["tail"]}


# projects

async def _find(ctx, name: str) -> dict:
    """{path, label, session}. The bot looks for the name in its own list of folders; "" is the home folder."""
    found = await call(ctx, "find", key=mark(name) if name else "~")
    if found is None:
        if name in (await projects(ctx, {}))["names"]:                      # it is there, only the bot does not go in
            why = "its name is not UTF-8" if "\ufffd" in name else "it is a link to a folder elsewhere"
            raise VpcError("refused", f"Claude cannot start in this folder: {why}.")
        raise VpcError("not_found", f"There is no such project on {ctx.pc} any more.")
    return found


async def _chats(ctx, path: str) -> list[dict]:
    found = await call(ctx, "chats", READS, path=path)
    _of(ctx).chats[path] = {chat["id"] for chat in found}
    return [{"id": chat["id"], "title": HALF.sub("\ufffd", chat["title"])[:TITLE], "mtime": int(chat["mtime"])} for chat in found]


async def projects(ctx, args):
    found = await call(ctx, "projects")
    return {"root": shown(found["root"]), "names": [shown(name) for name in found["names"]]}


async def project(ctx, args):
    found = await _find(ctx, args["name"])
    return {"label": shown(found["label"]), "folder": shown(found["path"]),
            "session": _whole(found["session"]) if found["session"] else None, "chats": await _chats(ctx, found["path"])}


# sessions

async def open_(ctx, args):
    """Starts Claude in a project or goes on with one of its past chats. A session that runs there is kept."""
    asked = {"name": args["name"], "chat": args.get("chat")}
    found = await _find(ctx, asked["name"])
    path, live = found["path"], found["session"]
    if asked["chat"] is not None and asked["chat"] not in _of(ctx).chats.get(path, ()):
        if asked["chat"] not in {chat["id"] for chat in await _chats(ctx, path)}:
            raise VpcError("not_found", "That chat is not there any more.")

    async def work(job) -> None:
        job.update(line="Waiting for its link.", rows=[asked | {"state": "starting"}])
        if live and live["url"] and not live["stopping"]:   # nothing to wait for, and nothing may be typed into it
            now = {"session": live["name"], "url": live["url"], "state": "running", "reused": True, "tail": ""}
        else:                                   # of one that is being stopped it says so
            now = await call(ctx, "open_chat", OPENS, path=path, chat=asked["chat"])
        key = mark(now["session"])
        if now["state"] == "exited" and ("stop", key) in _of(ctx).jobs:     # he did it, and the session has not gone yet
            now["state"] = "stopped"
        job["rows"].clear()                     # its one row says from here on how it ended
        job.update(line="It runs." if now["url"] else "It runs, but there is no link yet.", rows=[asked | {
            "key": key, **{name: now[name] for name in ("url", "state", "reused", "tail")}}])
        if now["state"] in FAILED:
            raise VpcError("failed", FAILED[now["state"]])
    return _join(ctx, ("open", path), f"Start Claude in {args['name'] or 'the home folder'}", work)


async def _session(ctx, key: str) -> dict:
    found = await call(ctx, "session", key=key)
    if found is None:
        raise VpcError("not_found", GONE)
    return found


async def stop(ctx, args):
    found = await _session(ctx, args["key"])

    async def work(job) -> None:
        job.update(line="It can take a minute.", rows=[{"key": args["key"]}])
        await call(ctx, "stop", STOPS, names=[found["name"]])
        job.update(line="Stopped.")
    return _join(ctx, ("stop", args["key"]), f"Stop Claude in {shown(found['label'])}", work)


async def clear(ctx, args):
    """Takes one off the list that has ended by itself. One that runs is never ended by this."""
    found = await call(ctx, "session", key=args["key"])
    if found and not found["dead"]:
        raise VpcError("refused", "It runs again. Stop it, if you want to end it.")
    if found:
        await call(ctx, "clear", names=[found["name"]])


async def stop_older(ctx, args):
    if args["before"] > ctx.app.clock.now() + 1:
        raise VpcError("bad_args", "That moment has not come yet.")

    async def work(job) -> None:
        job.update(line="It can take a minute.")
        stopped = await call(ctx, "stop_older", STOPS, before=args["before"])
        job.update(line=f"{stopped} stopped.", rows=[{"stopped": stopped}])
    return _join(ctx, ("older",), "Stop the sessions of the old Claude account", work)


# topics

async def read_all(ctx, args):
    return {"rows": [_row(session) for session in await call(ctx, "running")]}


async def read_one(ctx, args):
    if not isinstance(args.get("key"), str):
        raise VpcError("bad_args", "key: which session?")
    found = await call(ctx, "session", key=args["key"])
    return _whole(found) if found else {"gone": True}
