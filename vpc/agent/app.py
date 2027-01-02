"""The parts of the agent, and what each event of vpc-root means for them."""
import asyncio
import contextlib
import hashlib
import json
import logging
import os

from ..common import pcs, registry
from ..common.protocol import CLOSE_NOT_ALLOWED, CLOSE_RESTARTING
from .answers import Answers
from .areas import Areas
from .changes import Changes
from .config import Clock, Saved, complete
from .context import Ctx
from .ctl import Ctl
from .dispatch import Dispatch
from .door import Door
from .jobs import Jobs
from .known import Known
from .relock import Relock
from .rootclient import RootClient
from .server import Server
from .signed import Signed
from .sockets import Sockets
from .topics import Topics
from .transfer import Transfers

LAST_WORDS = 1                          # seconds: what was just said has to get through the door before it closes


class App:
    """An area gets it in setup(app) and teardown(app); what it may use there stands at the top of context.py."""

    def __init__(self, config: dict, areas: Areas | None = None):
        self.log = logging.getLogger("vpc.agent")
        self.config = complete(config)
        pcs.use(config)
        self.pc, self.shared, self.state_dir = config["pc"], pcs.me().shared, self.config["state_dir"]
        self.clock = Clock(self.config.get("clock"))
        self.state = Saved(os.path.join(self.state_dir, "agent-state.json"))
        self.prefs = Saved(os.path.join(self.state_dir, "prefs.json"))
        self.root = RootClient(self.config["root_socket"], self._event, self._root_up, self._root_lost)
        self.areas = areas or Areas({})
        self.door, self.jobs, self.changes = Door(self.config, self._caa), Jobs(self), Changes(self)
        self.answers, self.peers = Answers(self.clock, self.pc), None      # peers: the area `pcs` makes it
        self.relock, self.sockets, self.transfers = Relock(self), Sockets(self), Transfers(self)
        self.dispatch, self.topics, self.signed = Dispatch(self), Topics(self), Signed(self)
        self.known, self.server, self.ctl = Known(self), Server(self), Ctl(self)
        self.sessions: dict = {}                # sid -> Session
        self.waiting: set = set()               # handshakes
        self.off = self.stopping = False        # off: "Turn off virtual PC"
        self.ctx = Ctx(self)
        self._tasks: set[asyncio.Task] = set()

    def spawn(self, work) -> asyncio.Task:
        """A task that nobody waits for. asyncio itself would forget a running one."""
        task = asyncio.ensure_future(work)
        self._tasks.add(task)
        task.add_done_callback(self._ended)
        return task

    def _ended(self, task: asyncio.Task) -> None:
        self._tasks.discard(task)
        if not task.cancelled() and task.exception():
            self.log.error("a task failed", exc_info=task.exception())

    # start and stop

    async def start(self) -> None:
        run_dir = self.config["run_dir"]
        os.makedirs(run_dir, 0o700, exist_ok=True)
        os.makedirs(self.state_dir, 0o700, exist_ok=True)
        await self.areas.setup(self)
        self.spawn(self.root.keep())
        await self.root.first.wait()            # so that the audit lines of what follows arrive
        self.relock.recover()
        self.spawn(self.changes.recover())
        await self.server.start(os.path.join(run_dir, "agent.sock"))
        await self.ctl.start(os.path.join(run_dir, "ctl.sock"))
        self.spawn(self._every_second())

    async def stop(self) -> None:
        self.stopping = True                    # from here on nobody new is let in
        there = {*self.sessions.values(), *(handshake.session for handshake in self.waiting)}
        await self._said([self.spawn(self._close(session, CLOSE_RESTARTING)) for session in there])
        await self.door.stop()
        await self.ctl.stop()
        await self.server.stop()
        for name in ("agent.sock", "ctl.sock"):
            with contextlib.suppress(OSError):
                os.unlink(os.path.join(self.config["run_dir"], name))
        await self.jobs.close()
        await self.areas.teardown(self)
        tasks = list(self._tasks)
        for task in tasks:
            task.cancel()
        if tasks:
            await asyncio.wait(tasks, timeout=5)

    async def _every_second(self) -> None:
        while True:
            for look in (self.relock.look, self.known.look,
                         *(session.tick for session in list(self.sessions.values()))):
                try:
                    look()
                except Exception:
                    self.log.exception("a look at the clock failed")
            await asyncio.sleep(self.clock.poll)

    # vpc-root

    async def _root_up(self, hello: dict) -> None:
        mine = hashlib.sha256(json.dumps(registry.load(), sort_keys=True).encode()).hexdigest()
        if hello.get("registry_sha") != mine:
            self.log.error("vpc-root has another list of actions: one of the two is not updated")
        self.off = bool(hello.get("off"))
        if self.door.caa is not None:
            self._caa(self.door.caa)
        if self.off:
            self.known.clear()
            await self.door.stop()
        else:
            self.door.start()

    def _root_lost(self) -> None:
        """Every unlock was in its memory. The browsers come back and log in anew."""
        if self.stopping:                       # it was us who hung up; what is open is locked at the next start
            return
        self.log.warning("vpc-root has gone")
        self.changes.root_lost()
        self.jobs.root_lost()
        self.relock.everything()
        self.transfers.end()
        for handshake in list(self.waiting):    # its new start does not know the number that this socket was given
            self.spawn(self._close(handshake.session, CLOSE_RESTARTING))
        for session in list(self.sessions.values()):
            session.until = None
            self.spawn(session.release())
            self.spawn(self._close(session, CLOSE_RESTARTING))

    def _event(self, event: dict) -> None:
        kind, data = event["event"], {key: value for key, value in event.items() if key != "event"}
        if kind == "locked":
            session = self.sessions.get(data.get("sid"))
            if session:
                # the button Lock says `expired` as an unlock does whose hours are over, and it ends his uploads too
                reason = data.get("reason") or "expired"
                self.spawn(session.lock(reason, ran_out=reason == "expired" and not data.get("asked")))
        elif kind == "lock_all":
            self._lock_all("lock_all")
        elif kind == "revoked":     # also a device that has no socket just now holds addresses
            self.transfers.end(data["device"])
        elif kind == "change":
            if self.changes.from_root(data):
                self.door.hang_up()
                if self.peers is not None:
                    self.peers.redial()
        elif kind == "job":
            self.jobs.from_root(data)
        elif kind == "web_result":
            for handshake in list(self.waiting):
                handshake.web_result(data)
        elif kind == "off":
            self.off = True
            self.known.clear()
            self.spawn(self._turn_off())
        elif kind == "on":
            self.off = False
            self.door.start()
        elif kind in ("pcs", "join", "leave", "forget") and self.peers is not None:
            self._of_the_list(kind, data)

    def _of_the_list(self, kind: str, data: dict) -> None:
        """What vpc-root says about the list of PCs goes to the links between them (30.2)."""
        if kind == "pcs":
            self.peers.reload()
            self.topics.reread({"pcs"})
        elif kind == "join":
            self.peers.join(data["host"])
        elif kind == "leave":
            self.spawn(self.peers.leave(bool(data.get("purge"))))
        else:                                       # `forget`: that PC hears it before its link closes
            self.spawn(self.peers.farewell(data["host"]))
            self.peers.forgot(data["name"])

    def _caa(self, caa: bool) -> None:
        """What the door has seen in the DNS; vpc-root writes it into the page's settings (contracts 4)."""
        self.root.send("caa", caa=caa)

    def _lock_all(self, reason: str) -> list[asyncio.Task]:
        self.relock.everything()
        self.transfers.end()
        return [self.spawn(session.lock(reason)) for session in list(self.sessions.values())]

    async def _turn_off(self) -> None:
        """Nobody stays connected and the door closes. Terminals with what runs in them, and jobs, go on."""
        await self._said(self._lock_all("off") + [
            self.spawn(self._close(handshake.session, CLOSE_NOT_ALLOWED)) for handshake in list(self.waiting)])
        if self.off:
            await self.door.stop()

    async def _said(self, farewells: list[asyncio.Task]) -> None:
        """The door cuts everybody when it ends. A page that did not hear why says that the PC cannot be reached."""
        if farewells:
            await asyncio.wait(farewells, timeout=10)
            if self.door.runs:
                await asyncio.sleep(LAST_WORDS)

    async def _close(self, session, code: int) -> None:
        try:
            await session.close(code)
        except (ConnectionError, RuntimeError):
            pass

    # browsers

    def connected(self, device: str | None) -> bool:
        return any(session.device["id"] == device for session in self.sessions.values())

    def device_unlocked(self, device: str, until: float) -> None:
        """An unlock belongs to the device, so every connection of it is open now."""
        for session in list(self.sessions.values()):
            if session.device["id"] == device:
                session.set_unlocked(until)

    def broadcast(self, message: dict, key=None, unlocked: bool = False) -> None:
        """To every browser that may see it: with `unlocked` only to those that are."""
        for session in list(self.sessions.values()):
            if session.ready and (session.unlocked or not (unlocked or session.needs_unlock("L"))):
                session.out.put(message, key=key)

    def viewers(self) -> list[dict]:
        return [{"label": session.device["label"], "door": session.device["door"], "since": int(session.opened_at),
                 **{kind: any(one.session is session and one.kind == name for one in self.sockets.open)
                    for kind, name in (("screen", "screen"), ("terminal", "term"))}}
                for session in self.sessions.values() if session.ready]
