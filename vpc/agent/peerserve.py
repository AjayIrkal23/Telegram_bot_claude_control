"""What arrives at `/ws/peer` (contracts 27.4, 27.5), after the checks of server.py: the Origin is this PC's own. A
stranger until its first message with a right mac; only then does its socket take the place of the one before."""
import asyncio
import os

from aiohttp import WSMsgType

from ..common.protocol import b64u
from . import peerjoin, peerwire
from .known import household
from .peerlink import Link

STRANGERS, EACH = 8, 2
OTHER_VERSION = 4002


async def serve(links, ws, addr: str, failures: tuple) -> None:
    house = household(addr)
    if links.app.off or links.strangers.total() >= STRANGERS or links.strangers[house] >= EACH:
        await ws.close(code=1013)
        return
    links.strangers[house] += 1
    try:
        found = await asyncio.wait_for(_greet(links, ws, addr), peerwire.FIRST)
    except failures:
        found = None
    finally:
        links.strangers[house] -= 1
    if not found:
        await ws.close()
        return
    link, first = found
    if trusted := getattr(ws, "trusted", None):
        trusted()
    links.use(link)
    link.take(first)
    await asyncio.wait({link.task})


async def _greet(links, ws, addr: str) -> tuple[Link, dict] | None:
    message = await ws.receive()
    if message.type != WSMsgType.TEXT:
        return None
    data = peerwire.read(message.data, peerwire.FIRST_MOST)
    if data.get("t") == "join":
        await peerjoin.answer(links, ws, data, addr)
        return None
    theirs = peerwire.read_hello(data)
    host = theirs["host"]
    if not any(peer.host == host for peer in links.listed()):
        return None
    if theirs["v"] != peerwire.VERSION:
        # Anybody can say that hello. The side that waits calls the other one itself, whose certificate proves it.
        if not peerwire.calls(links.app.config["host"], host) and host not in links.links:
            links.app.spawn(links.connect(host))
        await ws.close(code=OTHER_VERSION, message=str(peerwire.VERSION).encode())
        return None
    nonce = b64u(os.urandom(32))
    keys = await links.app.root.call("peer_key", host=host, client_nonce=theirs["nonce"], server_nonce=nonce,
                                     client=False)                      # not_found: hung up before any word
    await ws.send_str(peerwire.hello(links.app.config["host"], nonce))
    message = await ws.receive()
    if message.type != WSMsgType.TEXT:
        return None
    wire = peerwire.Wire(keys)
    first = wire.open(message.data, peerwire.FIRST_MOST)
    return (Link(links, host, ws, wire), first) if first.get("op") == "card" else None
