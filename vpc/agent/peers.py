"""The links to the other PCs of his (contracts 27.4, 30.2), `app.peers`. This PC dials every peer whose host is
greater than its own and waits for the others; `serve` takes what arrives at `/ws/peer`."""
import asyncio
import logging
import os
from collections import Counter, deque

import aiohttp
from aiohttp import WSMsgType

from ..common import pcs
from ..common.protocol import VpcError, b64u
from . import peerjoin, peerserve, peerwire
from .peerbox import Box
from .peerlink import Link
from .peerops import Answers, for_root

log = logging.getLogger("vpc.agent")
CARD_EVERY = 300
LEAVE_WITHIN, RETIRE = 5, 1
NO_LINK = (aiohttp.ClientError, OSError, ValueError, KeyError, TypeError, RuntimeError, asyncio.TimeoutError, VpcError)


class PeerLinks:
    def __init__(self, app, listed=None, others=None):
        self.app = app
        # only a PC whose settings name its list has peers: a working copy would dial those of the repository
        self.listed = listed or (lambda: pcs.peers() if app.config.get("pcs") else ())
        self.others = others or (lambda: pcs.others() if app.config.get("pcs") else ())
        self.url = lambda host: f"wss://{host}/ws/peer"
        self.ssl = True                             # the certificate of the host is checked as everywhere
        self.links: dict[str, Link] = {}
        self.dialers: dict[str, asyncio.Task] = {}
        self.nudged = asyncio.Event()
        self.joins: dict[str, asyncio.Task] = {}
        self.resuming: asyncio.Task | None = None
        self.refused: deque = deque(maxlen=20)          # when the last refused joins went into the audit log
        self.known: set[str] = set()                    # every PC that could be reached at the last look at the list
        self.calling: dict[str, asyncio.Task] = {}      # one try at a time for a host, whoever asks for it
        self.cards: dict[str, dict] = {}
        self.outdated: dict[str, str] = {}          # host -> "this" | "that": which of the two is behind
        self.bot: dict = {}                         # ctl `bot_state`
        self.strangers: Counter = Counter()
        self.box = Box(app, os.path.join(app.state_dir, "peers-forgot.json"))
        self.ops = Answers(self)
        self.session: aiohttp.ClientSession | None = None

    async def start(self) -> None:
        self.session = aiohttp.ClientSession()
        self.reload()
        self.resuming = self.app.spawn(peerjoin.resume(self))

    async def stop(self) -> None:
        tasks = [*self.dialers.values(), *self.joins.values(), *self.calling.values(), *filter(None, [self.resuming])]
        for task in tasks:
            task.cancel()
        await asyncio.gather(*tasks, return_exceptions=True)
        for link in list(self.links.values()):
            await link.close()
        if self.session:
            await self.session.close()

    # what there is

    def name(self, host: str) -> str:
        return next((peer.name for peer in self.listed() if peer.host == host), host)

    def listing(self) -> str:
        """The host of the PC whose page lists all: this one, unless it accepts the page of another."""
        return next((peer.host for peer in self.listed() if peer.page == "theirs"), self.app.config["host"])

    def rows(self) -> list[dict]:
        return [{"name": peer.name, "host": peer.host, "online": peer.host in self.links} for peer in self.listed()]

    def reload(self) -> None:
        """The list has changed (event `pcs`)."""
        hosts = {peer.host for peer in self.listed()}
        for host in hosts:
            if peerwire.calls(self.app.config["host"], host) and host not in self.dialers:
                self.dialers[host] = self.app.spawn(self._dial(host))
        for host in [h for h in self.dialers if h not in hosts]:
            self.dialers.pop(host).cancel()
        for host in [h for h in self.links if h not in hosts]:
            self.app.spawn(self._retire(self.links[host]))
        known = hosts | {peer.host for peer in self.others()}
        if gone := self.known - known:              # a running transfer to it ends (contracts 27.8)
            names = {peer.name for peer in (*self.listed(), *self.others())}
            for copy in [c for c in self.app.transfers.copies.all.values() if c.host in gone]:
                copy.stop("cut" if copy.to in names else "off_list")     # cut: it only has another address now
        self.known = known

    async def _retire(self, link: Link) -> None:
        """A moment later, so that a goodbye that is on its way still goes out."""
        await asyncio.sleep(RETIRE)
        if self.links.get(link.host) is link and not any(p.host == link.host for p in self.listed()):
            await link.close()

    # asking, and what the bot gets

    async def ask(self, host: str, op: str, args: dict, timeout: float = 5):
        if not (link := self.links.get(host)):
            raise VpcError("busy", f"{self.name(host)} does not answer.")
        return await link.request(op, args, timeout)

    async def wait(self, seconds: float = 50) -> dict | None:
        return await self.box.wait(seconds)

    def forgot(self, name: str) -> None:
        self.box.forgot(name)

    # the link that this PC dials

    async def open(self, host: str):
        """A WebSocket to that PC, with its own host as Origin."""
        return await asyncio.wait_for(self.session.ws_connect(
            self.url(host), headers={"Origin": f"https://{host}"}, ssl=self.ssl, max_msg_size=4 * peerwire.MOST,
            compress=0), peerwire.FIRST)

    async def connect(self, host: str) -> Link | None:
        if not (task := self.calling.get(host)):
            task = self.calling[host] = self.app.spawn(self._connect(host))
            task.add_done_callback(lambda _: self.calling.pop(host, None))
        return await asyncio.shield(task)

    async def _connect(self, host: str) -> Link | None:
        ws = None
        try:
            ws = await self.open(host)
            nonce = b64u(os.urandom(32))
            await ws.send_str(peerwire.hello(self.app.config["host"], nonce))
            message = await ws.receive(timeout=peerwire.FIRST)
            if message.type == WSMsgType.CLOSE and message.data == peerserve.OTHER_VERSION:
                self.behind(host, int(message.extra))
                return None
            theirs = peerwire.read_hello(peerwire.read(message.data, peerwire.FIRST_MOST))
            if theirs["v"] != peerwire.VERSION:
                self.behind(host, theirs["v"])
                await ws.close(code=peerserve.OTHER_VERSION, message=str(peerwire.VERSION).encode())
                return None
            if theirs["host"] != host:
                raise ValueError("another PC")
            keys = await self.app.root.call("peer_key", host=host, client_nonce=nonce, server_nonce=theirs["nonce"],
                                            client=True)
            if not any(peer.host == host for peer in self.listed()):     # taken off while this was on the way
                await ws.close()
                return None
            link = Link(self, host, ws, peerwire.Wire(keys))
            self.use(link)
            return link
        except NO_LINK as error:
            log.debug("no link to %s (%s)", host, type(error).__name__)
            if ws:
                await ws.close()
            return None

    async def _dial(self, host: str) -> None:
        pause = 0
        while True:
            nudged = self.nudged            # taken before the try: a nudge during it counts
            if not self.app.off and host not in self.links and (link := await self.connect(host)):
                pause = 0
                await asyncio.wait({link.task})
            elif host in self.links:
                await asyncio.wait({self.links[host].task})
            pause = peerwire.pause(pause)
            if await self.app.clock.wait(nudged, pause):
                pause = 0

    def redial(self) -> None:
        """The door was hung up, so the network has changed: whoever waits to dial again does it now."""
        self.nudged.set()
        self.nudged = asyncio.Event()

    def behind(self, host: str, theirs: int) -> None:
        self.outdated[host] = "this" if theirs > peerwire.VERSION else "that"

    # both directions

    def use(self, link: Link) -> None:
        """Both have shown who they are: this socket takes the place of the one before."""
        old = self.links.get(link.host)
        self.links[link.host] = link
        if old:
            self.app.spawn(old.close())
        self.outdated.pop(link.host, None)
        link.task = self.app.spawn(link.run())
        link.task.add_done_callback(lambda _: self._ended(link))
        self.app.spawn(self._cards(link))

    def _ended(self, link: Link) -> None:
        if self.links.get(link.host) is link:
            del self.links[link.host]

    async def _cards(self, link: Link) -> None:
        """Asked at each new connection and every 5 minutes."""
        while not link.closed:
            try:
                await self.card(link.host)
            except VpcError as error:
                log.info("no card of %s (%s)", link.host, error.code)
            await asyncio.wait({link.task}, timeout=CARD_EVERY)

    async def card(self, host: str) -> dict:
        card = await self.ask(host, "card", {}, 10)
        if not isinstance(card, dict):
            raise VpcError("failed", "That is no card.")
        self.cards[host] = card
        await self.app.root.call("peer_card", host=host, card=for_root(self, host, card))
        return card

    # what arrives at /ws/peer

    async def serve(self, ws, addr: str = "") -> None:
        await peerserve.serve(self, ws, addr, NO_LINK)

    # events of vpc-root

    def join(self, host: str) -> None:
        if host not in self.joins or self.joins[host].done():
            self.joins[host] = self.app.spawn(peerjoin.run(self, host))

    async def farewell(self, host: str) -> None:
        """He took that PC off: it hears it over the link that is still there."""
        if link := self.links.get(host):
            try:
                await link.request("gone", {"keep": False}, LEAVE_WITHIN - 1)
            except VpcError:
                log.info("%s did not hear that it was taken off", host)
            await link.close()
            self._ended(link)

    async def leave(self, purge: bool) -> None:
        """This PC goes: `gone` to every peer, also to one whose call it would wait for; at most 5 s."""
        async def one(host: str) -> None:
            if link := self.links.get(host) or await self.connect(host):
                try:
                    await link.request("gone", {"keep": not purge}, LEAVE_WITHIN - 1)
                except VpcError:
                    log.info("%s did not hear that this PC goes", host)
        tasks = [self.app.spawn(one(peer.host)) for peer in self.listed()]
        if tasks:
            await asyncio.wait(tasks, timeout=LEAVE_WITHIN)

    def bot_state(self, told: dict) -> None:
        self.bot = told
        self.box.done(told.get("names") or [], {peer.name for peer in self.listed()})
