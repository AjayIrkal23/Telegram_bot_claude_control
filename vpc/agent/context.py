"""What an area gets from the agent (contracts 18): Topic, Stream, VpcError and ctx.

    HANDLERS = {"net.ping": ping}                   async def ping(ctx, args) -> data
    TOPICS = {"net": Topic(2, read)}                async def read(ctx, args) -> data; every None: read once
             {"journal": Stream(run)}               async def run(ctx, args, emit); `await emit(data)` waits for the
                                                    browser, so a slow one slows its own stream down and nothing else
    SOCKETS = {"term": serve}                       async def serve(ctx, ws, params); ws is aiohttp's WebSocketResponse
    async def setup(app), teardown(app)             for what runs without a browser: app.ctx, app.config, app.state_dir,
                                                    app.clock (now, mono, sleep, wait), app.spawn(coro), app.off,
                                                    app.jobs.rows(), await app.topics.read_once(name),
                                                    app.broadcast(message) to every browser that may see it
    async def caps(ctx) -> dict

Awaited:     env, run, guard, root.log, root.forward, root.notice, root.read, transfer.upload
Not awaited: emit, ticket, transfer.download, jobs.start, jobs.command, on_lock, paused, active

A topic that several browsers watch is read once for all of them, with a ctx that has `unlocked` but no `sid` and no
`device`. Topic(..., shared=False) is read for each browser with its own ctx."""
import asyncio
from collections.abc import Callable
from dataclasses import dataclass

from ..common.protocol import VpcError
from . import env as programs

__all__ = ["Ctx", "Stream", "Topic", "VpcError", "local_ctx"]


@dataclass(frozen=True)
class Topic:
    every: float | None
    read: Callable
    shared: bool = True


@dataclass(frozen=True)
class Stream:
    run: Callable


class _Root:
    def __init__(self, ctx: "Ctx"):
        self._ctx = ctx

    async def log(self, ev: str, detail: dict) -> None:
        """An audit line. It never fails for the caller: what was done is done."""
        ctx = self._ctx
        # also after the browser has gone, so that the line names the device. Not for `change_reverted`: without a sid
        # vpc-root knows that he did not see it, and says it in the chat.
        sid = {"sid": ctx.sid} if ctx.sid and (ctx.session.sid or ev != "change_reverted") else {}
        try:
            await ctx.app.root.call("log", ev=ev, detail=detail, **sid)
        except VpcError as error:
            ctx.app.log.error("no audit line for %s (%s)", ev, error.code)

    async def forward(self, app: str, title: str, body: str, chat: bool = True) -> None:
        """A notification of the desktop, to the phones that want it, and with `chat` to the chat when none took it."""
        await self._ctx.app.root.call("forward", app=app, title=title, body=body, chat=chat)

    async def notice(self, kind: str, text: str, view: str = "", tag: str = "", silent: bool = False) -> bool:
        """Something that the agent has seen (kind job, disk or away), for the phones only. False: no phone took it."""
        return await self._ctx.app.root.call("notice", kind=kind, text=text, view=view, tag=tag, silent=silent)

    async def read(self, what: str):
        return await self._ctx.app.root.call("read", what=what)


class _Jobs:
    def __init__(self, ctx: "Ctx"):
        self._ctx = ctx

    def start(self, title: str, work: Callable) -> dict:
        """work: async def work(job). Answer {"job": job["id"]}. The job goes on when the browser has gone."""
        return self._ctx.app.jobs.start(self._ctx.act, title, work)

    def command(self, title: str, argv: list[str], parse: Callable | None = None, env: dict | None = None) -> dict:
        """The same for a program: parse(line) gives a row, or None for a line of progress."""
        return self._ctx.app.jobs.command(self._ctx.act, title, argv, parse, env)


class _Transfer:
    def __init__(self, ctx: "Ctx"):
        self._ctx = ctx

    def download(self, name: str, writer: Callable, size: int | None = None) -> str:
        """writer: async def writer(write). In the event loop `await write(data)`; from a thread plain `write(data)`,
        which waits for the browser there, as vpc.common.files.zip_to and file_to need it."""
        return self._ctx.app.transfers.download(self._ctx, name, writer, size)

    async def upload(self, dir: str, name: str, size: int, mtime: int, overwrite: bool = False) -> dict:
        """The core leaves the audit line of the action itself, when the file is saved."""
        self._ctx.logs_later = True
        return await self._ctx.app.transfers.upload(self._ctx, dir, name, size, mtime, overwrite)


class Ctx:
    """`session` None: nobody's browser, as for the chat, a shared topic and the tests on a real PC."""

    def __init__(self, app, session=None, act: str = "", unlocked: bool = False, args: dict | None = None):
        self.app, self.session, self.act, self.args, self._unlocked = app, session, act, args or {}, unlocked
        self.pc, self.config, self.prefs = app.pc, app.config, app.prefs
        self.sid = session.sid if session else None
        self.device = session.device["id"] if session else None
        self.door = session.device["door"] if session else None
        self.root, self.jobs, self.transfer = _Root(self), _Jobs(self), _Transfer(self)
        self.socket = None              # the open socket whose handler has this ctx
        self.logs_later = False

    @property
    def switches(self) -> dict:
        return self.app.root.hello.get("switches") or {}

    @property
    def unlocked(self) -> bool:
        return self.session.unlocked if self.session else self._unlocked

    async def env(self) -> dict:
        return await programs.desktop_env(self.config.get("env"))

    async def run(self, argv: list[str], stdin=None, timeout: float = 20, env: dict | None = None):
        return await programs.run(argv, stdin, timeout, env)

    async def guard(self, kind: str, what: str, seconds: int, save: Callable, apply: Callable, restore: Callable,
                    keep: Callable | None = None) -> dict:
        """A change that goes back by itself. Answer {"change": change}; it is applied a second later.

        save() gives what restore needs, as JSON; apply() makes the change; restore(ctx, saved) takes it back and has
        to be a function of a module of vpc.agent, because after a crash only its name is left; keep() runs after
        Keep. All four may be async."""
        return await self.app.changes.guard(self, kind, what, seconds, save, apply, restore, keep)

    def emit(self, message: dict) -> None:
        """A message of contracts 5.4 to this browser, as {"t": "ask", "ask": …}."""
        if self.session:
            self.session.out.put(message)

    def ticket(self, socket: str, params: dict) -> str:
        return self.app.sockets.ticket(self, socket, params)

    def on_lock(self, callback: Callable) -> None:
        """Called (and awaited when it is async) as soon as the unlock ends, before the core closes the socket."""
        if self.session:
            (self.socket.callbacks if self.socket else self.session.callbacks).append(callback)

    def paused(self, on: bool) -> None:
        if self.socket:
            self.socket.paused = on
            self.app.relock.look()

    def active(self, kind: str) -> int:
        return self.app.sockets.active(kind)


def local_ctx(config: dict) -> Ctx:
    """The same without a browser session, on any settings (vpc/tests/real)."""
    from .app import App
    return App(config).ctx


async def settled(value):
    """What a callback of an area gave, awaited when it is async."""
    return await value if asyncio.iscoroutine(value) or asyncio.isfuture(value) else value
