"""The places of those who have not proven themselves (contracts 29, lines 4 and 7) and the socket of the other PCs
(27.4, first point)."""
import asyncio
import time
from types import SimpleNamespace

import aiohttp
import pytest
from aiohttp import web
from test_agent_core_world import ORIGIN, World, eventually, in_world

from vpc.agent import server
from vpc.agent.context import VpcError


async def status_of(w, path: str = "/ws/rpc", **options) -> int:
    """101 when it is let in (and leaves again), else the status of the refusal."""
    try:
        ws = await w.socket(path, **options)
    except aiohttp.WSServerHandshakeError as error:
        return error.status
    await ws.close()
    return 101


async def cut(ws) -> bool:
    """It has been ended: after what was said to it, the connection is over."""
    try:
        while (await ws.receive(timeout=1)).type == aiohttp.WSMsgType.TEXT:
            pass
    except asyncio.TimeoutError:
        return False
    return True


@in_world()
async def test_a_25th_address_is_greeted_within_a_second(w):
    first = [await w.socket(addr=f"198.51.100.0:{n}") for n in range(8)]
    for house in range(1, 24):
        for n in range(8):
            await w.socket(addr=f"198.51.100.{house}:{n}")
    assert w.app.server.strangers.total() == 192
    started = time.monotonic()
    b = await w.visitor(addr="192.0.2.200:1")
    assert time.monotonic() - started < 1 and b.hello["t"] == "hello"
    assert w.app.server.strangers.total() == 192
    assert await cut(first[0]) and not await cut(first[1])              # the oldest of one that holds the most
    assert await status_of(w, addr="198.51.100.5:99") == 503            # still eight for one address


def test_one_that_has_spoken_is_not_cut(monkeypatch):
    monkeypatch.setattr(server, "STRANGERS", 3)
    monkeypatch.setattr(server, "KEPT", 0)

    async def run():
        async with World() as w:
            w.root.answers["web_begin"] = {"req": "r", "n_a": "x", "expires": w.app.clock.now() + 60}
            spoke = [await w.visitor(addr=f"198.51.100.{n}:1") for n in range(3)]
            for b in spoke:
                await b.send(t="web_begin", pub="P", commit="c")
                await b.kind("web_challenge")
            assert await status_of(w, addr="192.0.2.1:1") == 503
    asyncio.run(run())


def test_strangers_do_not_push_out_the_address_that_he_comes_from(monkeypatch):
    monkeypatch.setattr(server, "STRANGERS", 6)
    monkeypatch.setattr(server, "KEPT", 2)

    async def run():
        async with World() as w:
            await (await w.browser()).close()
            await eventually(lambda: not w.app.sessions)
            home = [await w.socket(addr="203.0.113.9:1"), await w.socket(addr="203.0.113.9:2")]
            away = [await w.socket(addr=f"198.51.100.{n}:1") for n in range(2)]
            assert await status_of(w, addr="192.0.2.1:1") == 101        # four places for unknown ones, all taken
            assert await cut(away[0]) and not await cut(home[0]) and not await cut(home[1])
    asyncio.run(run())


class Peers:
    """The stand-in for PeerLinks: the first message with the right `mac` proves it."""

    def __init__(self):
        self.served, self.addrs = 0, []

    async def serve(self, ws, addr: str = "") -> None:
        self.served += 1
        self.addrs.append(addr)
        async for message in ws:
            if message.type == aiohttp.WSMsgType.TEXT and message.data == "right mac":
                ws.trusted()
                await ws.send_str("card")
            else:
                await ws.send_str("heard")


async def peer(w, addr: str, origin: str = ORIGIN):
    return await w.socket("/ws/peer", addr=addr, origin=origin)


@in_world()
async def test_without_the_area_there_is_no_peer_socket(w):
    assert w.app.peers is None
    assert await status_of(w, "/ws/peer") == 404


@in_world()
async def test_only_a_page_of_this_pc_and_the_first_message_has_ten_seconds(w):
    w.app.peers = Peers()
    assert await status_of(w, "/ws/peer", origin="https://pc-girni.docketrun.in") == 403
    proven, silent = await peer(w, "192.0.2.1:1"), await peer(w, "192.0.2.2:1")
    assert w.app.server.strangers.total() == 2
    await proven.send_str("right mac")
    assert (await proven.receive(timeout=2)).data == "card"
    assert w.app.server.strangers.total() == 1
    await eventually(lambda: w.app.peers.served == 2)
    # the links count their strangers by it, and vpc-root hears it with a request to join
    assert sorted(w.app.peers.addrs) == ["192.0.2.1:1", "192.0.2.2:1"]
    w.later(11)
    assert (await silent.receive(timeout=2)).type == aiohttp.WSMsgType.CLOSE and silent.close_code == 4008
    await proven.send_str("x" * 20_000)                             # past the 8 KiB of before
    assert (await proven.receive(timeout=2)).data == "heard" and not w.app.server.strangers


@in_world()
async def test_eight_peer_sockets_two_from_one_address(w):
    w.app.peers = Peers()
    for n in range(2):
        ws = await peer(w, "192.0.2.1:1")
        await ws.send_str("hello")                          # not silent, so it is not cut for another
        await ws.receive(timeout=2)
    assert await status_of(w, "/ws/peer", addr="192.0.2.1:9") == 503
    for n in range(2, 5):
        for _ in range(2):
            ws = await peer(w, f"192.0.2.{n}:1")
            await ws.send_str("hello")
            await ws.receive(timeout=2)
    assert await status_of(w, "/ws/peer", addr="192.0.2.9:1") == 503
    assert await status_of(w, addr="192.0.2.9:1") == 101            # the browsers have their own places


def test_a_peer_that_the_strangers_refuse_cuts_no_silent_peer_socket():
    """The two tables of a peer socket: neither cuts for a newcomer that the other one refuses."""
    class Silent:
        silent, cuts = True, 0

        def cut(self):
            Silent.cuts += 1
    door = server.Server(SimpleNamespace(known=SimpleNamespace(has=lambda house: False)))
    for number in range(server.PEERS):              # the places of the other PCs are taken, all silent
        door._peers.take(f"p{number // server.PEERS_EACH}", server.PEERS).ws = Silent()
    for _ in range(server.STRANGERS_EACH):          # and this address has all its places among the strangers
        door._places.take("pc", server.STRANGERS).ws = Silent()
    with pytest.raises(web.HTTPServiceUnavailable):
        door._take("pc", True)
    assert Silent.cuts == 0 and door._peers.count.total() == server.PEERS
    assert len(door._take("new", True)) == 2 and Silent.cuts == 1      # one that is taken gets the place of another


@in_world()
async def test_a_peer_socket_says_at_most_8_kib_before_it_is_proven(w):
    w.app.peers = Peers()
    ws = await peer(w, "192.0.2.1:1")
    await ws.send_str("x" * 20_000)
    closed = await ws.receive(timeout=2)
    assert closed.type == aiohttp.WSMsgType.CLOSE and ws.close_code == 4009


@in_world()
async def test_no_peer_while_it_is_turned_off(w):
    w.app.peers = Peers()
    w.root.answers["web_begin"] = VpcError("door_closed", "Off.")
    w.root.event("off")
    await eventually(lambda: w.app.off)
    assert await status_of(w, "/ws/peer") == 503
