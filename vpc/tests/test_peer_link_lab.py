"""Two agents' links, for the tests of the link and of what one PC asks another (no test of its own). vpc-root is a
stand-in that derives keys."""
import asyncio
import hashlib
import logging
import tempfile
from types import SimpleNamespace

import pytest
from aiohttp import web

from vpc.agent import peers as module
from vpc.agent.config import Clock
from vpc.common.pcs import Peer
from vpc.common.protocol import VpcError, b64u

A, B = "pc-a.example.org", "pc-b.example.org"
KEYS = {"out": b64u(b"o" * 32), "in": b64u(b"i" * 32)}


def keys_of(fields: dict, host: str) -> dict:
    """Both ends derive the same from the two hosts and the two nonces."""
    client, server = (host, fields["host"]) if fields["client"] else (fields["host"], host)
    seed = f"{client} {server} {fields['client_nonce']} {fields['server_nonce']}"
    one, two = (b64u(hashlib.sha256(f"{way} {seed}".encode()).digest()) for way in ("c2s", "s2c"))
    return {"out": one, "in": two} if fields["client"] else {"out": two, "in": one}


class Root:
    def __init__(self, host: str):
        self.host, self.calls, self.answers = host, [], {}

    async def call(self, op: str, timeout: float = 30, **fields):
        self.calls.append((op, fields))
        answer = self.answers.get(op, keys_of if op == "peer_key" else True)
        if callable(answer):
            answer = answer(fields, self.host) if op == "peer_key" else answer(fields)
        if isinstance(answer, VpcError):
            raise answer
        return answer

    def of(self, op: str) -> list[dict]:
        return [fields for name, fields in self.calls if name == op]


class App:
    def __init__(self, folder: str, pc: str, host: str, shared: bool = False):
        self.pc, self.shared, self.state_dir = pc, shared, folder
        self.config = {"host": host, "pc": pc, "web_root": folder, "pcs": "given by the test"}
        self.clock = Clock(f"{folder}/clock-{pc}")
        self.clock.poll, self.clock_file = 0.02, f"{folder}/clock-{pc}"
        self.root, self.off, self.log = Root(host), False, logging.getLogger("test")
        self.sessions, self.relock, self.prefs = {}, SimpleNamespace(open={}), {}
        self.door = SimpleNamespace(links=1)
        self.transfers = SimpleNamespace(copies=SimpleNamespace(all={}))
        self.tasks: set = set()

    def spawn(self, work):
        task = asyncio.ensure_future(work)
        self.tasks.add(task)
        task.add_done_callback(self.tasks.discard)
        return task

    def later(self, seconds: float):
        with open(self.clock_file, "w") as file:
            file.write(str(seconds))


class Pair:
    """Two agents' links: a (dials, its host is the smaller one) and b, which listens on a port of the test."""

    def __init__(self, **shared):
        self.folder = tempfile.mkdtemp(prefix="vpcl")
        self.shared = shared
        self.arrived = []

    def links(self, app, other: str, name: str, **kw):
        listed = [Peer(other, name, "linux", self.shared.get(name, False), "mine", "R", 7)]
        app.peers = module.PeerLinks(app, listed=lambda: listed, others=lambda: ())
        app.listed = listed
        return app.peers

    async def __aenter__(self):
        self.a, self.b = App(self.folder, "alfa", A), App(self.folder, "bravo", B)
        self.links(self.a, B, "bravo")
        self.links(self.b, A, "alfa")

        self.runners, ports = [], {}
        for app, host in ((self.a, A), (self.b, B)):
            ports[host] = await self.listen(app)
        self.a.peers.url = self.b.peers.url = lambda host: f"http://127.0.0.1:{ports[host]}/ws/peer"
        return self

    async def listen(self, app) -> int:
        """server.py's part: the socket of /ws/peer, handed to the links."""
        async def serve(request):
            ws = web.WebSocketResponse()
            await ws.prepare(request)
            if app is self.b:
                self.arrived.append(request.headers.get("Origin"))
            await app.peers.serve(ws, "192.0.2.1")
            return ws
        site = web.Application()
        site.router.add_get("/ws/peer", serve)
        self.runners.append(web.AppRunner(site, shutdown_timeout=1))
        await self.runners[-1].setup()
        await web.TCPSite(self.runners[-1], "127.0.0.1", 0).start()
        return self.runners[-1].addresses[0][1]

    async def __aexit__(self, *_):
        for app in (self.a, self.b):
            await app.peers.stop()
            for task in list(app.tasks):
                task.cancel()
        for runner in self.runners:
            await runner.cleanup()

    async def linked(self):
        await self.a.peers.start()
        await self.b.peers.start()
        await eventually(lambda: self.a.peers.rows()[0]["online"] and self.b.peers.rows()[0]["online"])
        return self


async def eventually(fits, seconds: float = 5):
    end = asyncio.get_running_loop().time() + seconds
    while not (value := fits()):
        assert asyncio.get_running_loop().time() < end, "it never came true"
        await asyncio.sleep(0.01)
    return value


def run(test):
    def inner(monkeypatch):
        monkeypatch.setattr(module, "RETIRE", 0.05)

        async def body():
            async with Pair() as pair:
                await test(pair, monkeypatch)
        asyncio.run(asyncio.wait_for(body(), 30))
    inner.__name__, inner.__doc__ = test.__name__, test.__doc__
    return inner


@pytest.fixture(autouse=True)
def nothing_of_this_pc(monkeypatch):
    """A card reads files of the one who runs the test; here it does not."""
    async def card(self, asker, args):
        return {"name": self.app.pc, "host": self.app.config["host"]}
    monkeypatch.setattr(module.Answers, "card", card)
