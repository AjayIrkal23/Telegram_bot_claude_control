"""What the door reaches (contracts 4): three sockets, downloads and uploads, on a Unix socket of the user."""
import ipaddress
import logging
import os
from collections import Counter

from aiohttp import web

from .handshake import Handshake
from .outbox import Socket
from .session import Session

log = logging.getLogger("vpc.agent")
STRANGERS = 32                          # sockets that have not proven themselves, on the PC and from one address
STRANGERS_EACH = 8


def household(addr: str) -> str:
    """The address without its port; of IPv6 the network, because one visitor has all of its addresses."""
    host = addr.rpartition(":")[0].strip("[]") if addr.count(":") == 1 or addr.startswith("[") else addr
    try:
        ip = ipaddress.ip_address(host)
    except ValueError:
        return host
    return str(ip) if ip.version == 4 else str(ipaddress.ip_network((ip, 64), strict=False))


class Server:
    def __init__(self, app):
        self.app = app
        self.strangers: Counter = Counter()
        self._runner: web.AppRunner | None = None

    async def start(self, path: str) -> None:
        site = web.Application()
        site.router.add_get("/ws/rpc", self._rpc, allow_head=False)
        site.router.add_get("/ws/{kind:term|screen}", self._socket, allow_head=False)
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

    async def _admit(self, request: web.Request) -> tuple[Socket, str, "_Slot"]:
        """A place among the strangers and the open WebSocket, or a refusal before it is one."""
        origin, addr = request.headers.get("Origin", ""), request.headers.get("X-Vpc-Addr", "")
        if origin not in self.app.config["origins"]:
            raise web.HTTPForbidden()
        house = household(addr)
        if self.app.off or not self.app.root.up or self.strangers.total() >= STRANGERS \
                or self.strangers[house] >= STRANGERS_EACH:
            raise web.HTTPServiceUnavailable()
        slot, ws = _Slot(self.strangers, house), Socket()
        try:
            await ws.prepare(request)
        except BaseException:
            slot.free()
            raise
        return ws, addr, slot

    async def _rpc(self, request: web.Request) -> web.StreamResponse:
        ws, addr, slot = await self._admit(request)
        session = Session(self.app, ws, addr, request.headers["Origin"])
        sending = self.app.spawn(session.out.run())
        try:
            if await Handshake(session).run():
                slot.free()
                await session.serve()
        finally:
            slot.free()
            sending.cancel()
            self.app.spawn(session.gone())          # on its own: this handler may be cancelled a second time
        await ws.close()
        return ws

    async def _socket(self, request: web.Request) -> web.StreamResponse:
        ws, _, slot = await self._admit(request)

        def trusted() -> None:
            ws.trusted()
            slot.free()
        try:
            await self.app.sockets.serve(ws, request.match_info["kind"], trusted)
        finally:
            slot.free()
        return ws


class _Slot:
    def __init__(self, strangers: Counter, house: str):
        self.strangers, self.house, self.taken = strangers, house, True
        strangers[house] += 1

    def free(self) -> None:
        if self.taken:
            self.taken = False
            self.strangers[self.house] -= 1
            if not self.strangers[self.house]:
                del self.strangers[self.house]
