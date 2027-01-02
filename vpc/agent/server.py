"""What the door reaches (contracts 4): the sockets of the browsers and of the other PCs, downloads and uploads, on a
Unix socket of the user."""
import logging
import os

from aiohttp import web

from ..common.protocol import CLOSE_NO_AUTH
from .config import origins
from .handshake import FIRST, Handshake
from .known import household
from .outbox import Socket
from .places import Places
from .session import Session

log = logging.getLogger("vpc.agent")
STRANGERS = 256                         # sockets that have not proven themselves, on the PC and from one address
STRANGERS_EACH = 8
KEPT = 64                               # of them for addresses that he has logged in from lately
PEERS, PEERS_EACH = 8, 2                # of them on /ws/peer (27.4)


class Server:
    def __init__(self, app):
        self.app = app
        self._places, self._peers = Places(STRANGERS_EACH), Places(PEERS_EACH)
        self.strangers = self._places.count
        self._runner: web.AppRunner | None = None

    async def start(self, path: str) -> None:
        site = web.Application()
        site.router.add_get("/ws/rpc", self._rpc, allow_head=False)
        site.router.add_get("/ws/{kind:term|screen|talk}", self._socket, allow_head=False)
        site.router.add_get("/ws/peer", self._peer, allow_head=False)
        site.router.add_get("/dl/{token}", self.app.transfers.serve)
        site.router.add_put("/up/{token}", self.app.transfers.serve)
        # handler_cancellation: a lost connection ends its handler at once, whatever it waits for
        # lingering_time: so long the rest of a body is read after a refusal, that the browser gets to see the answer
        self._runner = web.AppRunner(site, handler_cancellation=True, access_log=None, shutdown_timeout=3,
                                     lingering_time=2)
        await self._runner.setup()
        await web.UnixSite(self._runner, path).start()
        os.chmod(path, 0o600)

    async def stop(self) -> None:
        if self._runner:
            await self._runner.cleanup()

    async def _admit(self, request: web.Request, pages: list[str] | None = None) -> tuple[Socket, str, list]:
        """A place among the strangers and the open WebSocket, or a refusal before it is one. pages: the origins of
        the socket of the other PCs, which has places of its own besides."""
        origin, addr = request.headers.get("Origin", ""), request.headers.get("X-Vpc-Addr", "")
        if origin not in (pages or origins(self.app.config)):
            raise web.HTTPForbidden()
        if self.app.off or self.app.stopping or not self.app.root.up:
            raise web.HTTPServiceUnavailable()
        slots = self._take(household(addr), pages is not None)
        ws = Socket()
        ws.on_proven = lambda: _free(slots)
        try:
            await ws.prepare(request)
        except BaseException:
            _free(slots)
            raise
        for slot in slots:
            slot.ws = ws
        return ws, addr, slots

    def _take(self, house: str, peer: bool) -> list:
        known = self.app.known.has(house)
        wanted = [(self._peers, PEERS, lambda other: True)] if peer else []
        wanted.append((self._places, STRANGERS if known else STRANGERS - KEPT,
                       lambda other: known or not self.app.known.has(other)))
        # every table is asked before one takes, because taking may cut: whom one refuses cuts nobody's silent socket
        if not all(table.fits(house, most, spare) for table, most, spare in wanted):
            raise web.HTTPServiceUnavailable()
        return [table.take(house, most, spare) for table, most, spare in wanted]

    async def _rpc(self, request: web.Request) -> web.StreamResponse:
        ws, addr, slots = await self._admit(request)
        session = Session(self.app, ws, addr, request.headers["Origin"])
        sending = self.app.spawn(session.out.run())
        try:
            if await Handshake(session).run():
                await session.serve()
        finally:
            _free(slots)
            sending.cancel()
            self.app.spawn(session.gone())          # on its own: this handler may be cancelled a second time
        await ws.close()
        return ws

    async def _socket(self, request: web.Request) -> web.StreamResponse:
        ws, _, slots = await self._admit(request)
        try:
            await self.app.sockets.serve(ws, request.match_info["kind"], ws.trusted)
        finally:
            _free(slots)
        return ws

    async def _peer(self, request: web.Request) -> web.StreamResponse:
        """Another PC (27.4). app.peers checks who it is and calls ws.trusted() when it knows."""
        if self.app.peers is None:
            raise web.HTTPNotFound()
        ws, addr, slots = await self._admit(request, [f"https://{self.app.config['host']}"])
        watch = self.app.spawn(self._prove(ws))
        try:
            await self.app.peers.serve(ws, addr)
        finally:
            watch.cancel()
            _free(slots)
        return ws

    async def _prove(self, ws: Socket) -> None:
        await self.app.clock.sleep(FIRST)           # so long it has for its first right message
        if not ws.proven:
            await ws.close(code=CLOSE_NO_AUTH)


def _free(slots) -> None:
    for slot in slots:
        slot.free()
