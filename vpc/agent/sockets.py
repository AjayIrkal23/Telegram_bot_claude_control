"""/ws/term and /ws/screen: a ticket opens one, and it lives as long as its browser is connected and unlocked."""
import asyncio
import json
import logging
import re
import secrets

from aiohttp import WSMsgType

from ..common.protocol import APP_NAME, CLOSE_NOT_ALLOWED, VpcError
from .context import Ctx, settled
from .outbox import Socket, parse
from .rootterm import ATTACH, carry

log = logging.getLogger("vpc.agent")
TICKET = 30                             # seconds
TICKETS = 256
FIRST = 10                              # seconds for the message with the ticket
END = 2                                 # seconds for an area to release what it holds when the unlock ends
INPUT = re.compile(r'\s*\{\s*"t"\s*:\s*"(?:mv|btn|wheel|key|tap|text|paste|copy|take_control)"')
# what the terminal of the page sends by itself: focus, and answers to a program (tmux asks at each new connection)
ANSWERS = re.compile(rb"(?:\x1b(?:\[(?:[?>]?[\d;]*(?:[cnRtIO]|\$y)|\?\d+u)|[\]P][^\x07\x1b]+(?:\x07|\x1b\\)))+")

# whether he can see the terminal: only the page knows, because a tab behind another one and a page in the background stay connected
SEEN = re.compile(r'\s*\{\s*"t"\s*:\s*"seen"\s*,\s*"on"\s*:\s*(true|false)\s*\}\s*')


class Open:
    def __init__(self, kind: str, session, ws: Socket):
        self.kind, self.session, self.ws = kind, session, ws
        self.callbacks: list = []
        self.paused = False
        self.sees = ""                  # the terminal that he can see in it now
        self.root = False               # a terminal of root: it goes on in vpc-root when the agent ends
        self.task: asyncio.Task | None = None


class Sockets:
    def __init__(self, app):
        self.app = app
        self.open: set[Open] = set()
        self._tickets: dict[str, tuple] = {}

    def ticket(self, ctx: Ctx, kind: str, params: dict) -> str:
        now = self.app.clock.mono()
        self._tickets = {key: value for key, value in self._tickets.items() if value[0] > now}
        if len(self._tickets) >= TICKETS:
            raise VpcError("busy", "Too many tickets are open.")
        ticket = secrets.token_urlsafe(24)
        self._tickets[ticket] = (now + TICKET, kind, ctx.session, params)
        return ticket

    def take(self, ticket, kind: str) -> tuple:
        """(session, params) of a ticket, which is over with that; (None, {}) when it is none for this socket."""
        until, meant, session, params = self._tickets.pop(ticket if isinstance(ticket, str) else "", (0, "", None, {}))
        return (session, params) if until > self.app.clock.mono() and meant == kind else (None, {})

    def active(self, kind: str) -> int:
        return sum(1 for one in self.open if one.kind == kind and not one.paused)

    def watching(self, device: str) -> bool:
        return any(one.kind == "screen" and not one.paused and one.session.device["id"] == device for one in self.open)

    def seen(self) -> set[str]:
        """The terminals that somebody can see now, his and those of root."""
        return {one.sees for one in self.open if one.sees}

    async def serve(self, ws: Socket, kind: str, trusted) -> None:
        """The whole life of one socket. trusted() is called once the ticket was good."""
        try:
            first = await ws.receive(FIRST)
            message = parse(first.data) if first.type == WSMsgType.TEXT else None
        except asyncio.TimeoutError:
            message = None
        session, params = self.take((message or {}).get("ticket"), kind)
        if session is None or not session.sid or not session.unlocked:
            await ws.close(code=CLOSE_NOT_ALLOWED)
            return
        trusted()
        one = Open(kind, session, ws)
        one.root = ATTACH in params

        def heard(message) -> None:
            self._used(kind, session, message)
            if kind == "term" and message.type == WSMsgType.TEXT and (said := SEEN.fullmatch(message.data)):
                one.sees = params["id"] if said[1] == "true" else ""
        ws.on_input = heard
        ctx = Ctx(self.app, session, act=f"{kind}.socket")
        ctx.socket = one
        handler = carry if ATTACH in params else self.app.areas.sockets.get(kind)
        one.task = self.app.spawn(self._handle(handler, ctx, ws, params))
        self.open.add(one)
        self.app.relock.look()
        try:
            await asyncio.wait({one.task})
        finally:                                # the browser has gone, or the handler has ended
            one.task.cancel()
            self.open.discard(one)
            self.app.relock.look()
            await asyncio.wait({one.task}, timeout=END + 3)
        await ws.close(code=1000 if session.unlocked else CLOSE_NOT_ALLOWED)

    async def _handle(self, handler, ctx: Ctx, ws: Socket, params: dict) -> None:
        try:
            if handler is None:
                raise VpcError("not_supported", f"This part of {APP_NAME} does not run on {self.app.pc}.")
            await handler(ctx, ws, params)
        except ConnectionError:                 # the browser went away while it was being written to
            pass
        except VpcError as error:
            await self._say(ws, error.code, error.msg)
        except Exception:
            log.exception("the socket of %s failed", ctx.act)
            await self._say(ws, "failed", f"Something went wrong on {self.app.pc}.")

    @staticmethod
    async def _say(ws: Socket, code: str, msg: str) -> None:
        try:
            await ws.send_str(json.dumps({"t": "error", "code": code, "msg": msg}))
        except (ConnectionError, RuntimeError):
            pass

    @staticmethod
    def _used(kind: str, session, message) -> None:
        """Keys and pointer count as use, what the app sends by itself (ack, resize, ping, answers) does not."""
        if kind == "term":
            his = message.type == WSMsgType.BINARY and not ANSWERS.fullmatch(message.data)
        else:
            his = message.type == WSMsgType.TEXT and INPUT.match(message.data)
        if his:
            session.used()

    async def end(self, session, callbacks=()) -> None:
        """The unlock or the connection of this browser is over: first let go of keys, then end the sockets."""
        self._tickets = {key: value for key, value in self._tickets.items() if value[2] is not session}
        mine = [one for one in self.open if one.session is session]
        await asyncio.gather(self._release(list(callbacks)), *(self._end(one) for one in mine))

    async def _end(self, one: Open) -> None:
        await self._release(one.callbacks)
        one.task.cancel()
        await asyncio.wait({one.task}, timeout=END + 3)

    async def _release(self, callbacks: list) -> None:
        async def one(callback):
            try:
                await asyncio.wait_for(settled(callback()), END)
            except Exception:
                log.exception("a callback of on_lock failed")
        await asyncio.gather(*(one(callback) for callback in callbacks))
