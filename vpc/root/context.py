"""The parts of vpc-root together (Core), and `rctx`, what a root verb gets (contracts 18)."""
import asyncio
import inspect
import os
import traceback

from vpc.common.protocol import VpcError

from . import areas
from .audit import Audit, journal
from .auth.devices import Devices
from .auth.guesses import Guesses
from .auth.invite import Invites
from .auth.keys import RootKey
from .auth.login import Login
from .auth.pairing import Pairing
from .auth.passes import Passes
from .auth.peers import Peers
from .auth.pin import Pins
from .auth.sessions import Session, Sessions
from .auth.signed import Signed
from .auth.unlock import Unlocking
from .auth.web import Web
from .clock import Clock
from .guard import Changes
from .jobs import Jobs
from .notices import Notices
from .runner import Runner
from .store import Store
from .tickets import Tickets, send_pieces

NOTE_TIME = 300


class Core:
    """Made inside a running event loop. emit is set by the server: it hands an event to the agent."""

    def __init__(self, config):
        self.config = config
        self.clock = Clock(config.clock_file, told=config.clock_synced)
        self.store = Store(config.state_dir, self.clock)
        config.run_dir.mkdir(parents=True, exist_ok=True, mode=0o755)
        self.audit = Audit(config.log_dir, config.pc, self.clock)
        self.key = RootKey(self.store.path("root_key").with_suffix(".pem"), config.host)
        self.runner, self.areas = Runner(config), areas.load()
        self.emit = lambda event: None
        self.held = -1                          # the lock that keeps a second vpc-root away (main.py)
        self._tasks: set[asyncio.Task] = set()
        self.tickets, self.notices = Tickets(self), Notices(self)
        self.sessions, self.devices, self.pins = Sessions(self), Devices(self), Pins(self)
        self.guesses, self.login, self.passes = Guesses(self), Login(self), Passes(self)
        self.pairing, self.web, self.unlocking, self.signed = Pairing(self), Web(self), Unlocking(self), Signed(self)
        self.caa: bool | None = None            # what the door found in the DNS (section 4)
        self.changes, self.jobs = Changes(self), Jobs(self)
        self.peers, self.invites = Peers(self), Invites(self)
        config.peer_bots = self.peers.bot_ids
        self.push = None                        # notifications on his phones, when the area `push` is there
        self.on_lock: list = []                 # what areas have to end when everything is locked: plain functions

    async def set_up(self) -> None:
        """setup(core) of every area that has one, before the socket opens. One that fails stops nobody else."""
        try:
            self.invites.look_moved()           # a new address: the other PCs have to hear of it (27.8)
            # A write that was cut off leaves the files behind peers.json. A broken one is no empty list.
            if "peers" not in self.store.broken and (self.config.setup / "page.json").is_file():
                self.peers.write()
        except Exception as error:
            self.broke(error)
        for setup in self.areas.setups:
            try:
                done = setup(self)
                if inspect.isawaitable(done):
                    await done
            except Exception as error:
                self.broke(error)

    # running things

    async def run(self, argv: list[str], input: str | bytes | None = None, timeout: float = 60,
                  env: dict | None = None) -> tuple[int, str, str]:
        running, given_up = [], False

        def started(child) -> None:
            running.append(child)
            if given_up:
                self.runner.stop(child)
        try:
            return await asyncio.get_running_loop().run_in_executor(
                None, lambda: self.runner(argv, input, timeout, env, started))
        except asyncio.CancelledError:          # a change that took too long is undone now: it must not go on beside
            given_up = True
            for child in running:
                self.runner.stop(child)
            raise

    def spawn(self, work) -> asyncio.Task:
        """Something that goes on by itself; what breaks in it reaches the journal."""
        task = asyncio.ensure_future(work)
        self._tasks.add(task)
        task.add_done_callback(self._ended)
        return task

    def _ended(self, task: asyncio.Task) -> None:
        self._tasks.discard(task)
        if not task.cancelled() and task.exception():
            self.broke(task.exception())

    @staticmethod
    def broke(error: BaseException) -> None:
        """Where it broke, never what the error says: that may be a secret or a stranger's text."""
        frames = traceback.extract_tb(error.__traceback__)[-4:]
        journal(f"error {type(error).__name__} at "
                + " > ".join(f"{os.path.basename(f.filename)}:{f.lineno}" for f in frames))

    async def tick(self) -> None:
        """Once a second: what ends by itself."""
        while True:
            self.clock.look()
            for part in (self.sessions, self.devices, self.web, self.changes, self.jobs, self.tickets, self.audit):
                try:
                    part.sweep()
                except Exception as error:      # the others still have to end what is theirs
                    self.broke(error)
            if self.clock.now() - self.store.state["t"] > NOTE_TIME:
                self.note_time()
            await asyncio.sleep(1)

    def note_time(self) -> None:
        """Writes down how late it is: the next start begins there, also when the clock was set back meanwhile."""
        self.store.edit_quietly("state", lambda new: new.update(lead=self.clock.lead))

    # locking

    def lock_all(self) -> None:
        """No unlock, no fingerprint token, no view and no code is left. Programs go on running."""
        self.tickets.clear()
        self.sessions.lock_all()
        self.pairing.drop_code()
        self.web.drop_all()
        self.emit({"event": "lock_all"})
        try:
            self.devices.forget_tokens()
        finally:                                # with push, no phone hears of this PC until its next unlock
            for ends in [*self.on_lock, *([lambda: self.push.lapse()] if self.push else [])]:
                try:
                    ends()
                except Exception as error:      # stops neither the others nor the lock
                    self.broke(error)

    def off(self) -> None:
        """Holds at once; the agent hears it after the answer has left, because it then cuts every browser."""
        try:
            with self.store.edit("state", closing=True) as new:
                new["off"] = True
        finally:
            try:
                self.lock_all()
            finally:
                self.sessions.end_all()
                asyncio.get_running_loop().call_soon(self.emit, {"event": "off"})

    def on(self) -> None:
        with self.store.edit("state") as new:
            new["off"] = False
        self.audit.write("on")
        self.emit({"event": "on"})

    def trust_clock(self) -> None:
        """Root at the PC lets somebody in: then the time of day is right too, whatever we thought before."""
        self.clock.trust()
        self.store.edit_quietly("state", lambda new: new.update(lead=self.clock.lead))

    def context(self, session: Session | None = None, act: str = "", **more) -> "Rctx":
        return Rctx(self, session, act, **more)


class Rctx:
    """What a verb, a stream or a read of vpc/root/areas gets.

    guard: `prepare` (async, may refuse with VpcError) runs before the answer and may return parts of `undo` that it
    has read from the PC; `apply` (async) makes the change 1 s after the answer; `keep` (async) runs at Keep, while
    nothing can undo it yet. `devices` are interface names for NetworkManager's checkpoint, `new_profiles` when the
    change makes a profile. `undo` is data for undo.py: {"files": {path: {"b64", "mode"}}, "run": [argv, …]}, files
    first. The verb answers {"change": change}. A `count` needs no undo.py: after `seconds` it calls `apply` (None when
    the system does it by itself), and power.cancel is `await rctx.cancel_count()`, which runs `undo["run"]`."""

    VpcError = VpcError

    def __init__(self, core: Core, session: Session | None, act: str, seal=None, proof: str | None = None,
                 opened_at: float = 0, respond=None):
        self.core, self.session, self.act, self.respond = core, session, act, respond
        self.config, self.clock = core.config, core.clock
        self.device = session.device if session else None
        self.sid = session.sid if session else None
        self.seal, self.proof, self.opened_at = seal, proof, opened_at

    async def run(self, argv: list[str], input: str | bytes | None = None, timeout: float = 60,
                  env: dict | None = None) -> tuple[int, str, str]:
        """(rc, out, err). A name without a folder is looked up in /usr/bin and /usr/sbin. A secret goes into input."""
        return await self.core.run(argv, input, timeout, env)

    async def guard(self, kind: str, what: str, seconds: float, devices=(), prepare=None, apply=None,
                    undo: dict | None = None, keep=None, new_profiles: bool = False) -> dict:
        return await self.core.changes.start(kind, what, seconds, devices, prepare, apply, undo, keep, new_profiles)

    async def cancel_count(self) -> bool:
        return await self.core.changes.cancel()

    async def job(self, title: str, argv: list[str], env: dict | None = None, parse=None) -> dict:
        """parse has to be a plain function of a module, because the job may outlive this process."""
        return await self.core.jobs.start(title, self.act, argv, env, parse)

    def notice(self, text: str, silent: bool = True) -> None:
        self.core.notices.say(text, silent)

    def audit(self, ev: str, detail: dict | None = None) -> None:
        self.core.audit.write(ev, detail, self.device)

    def reply(self, answer: dict) -> dict:
        """{"reply": …}: the answer, sealed for the one who asked."""
        if not self.seal:
            raise VpcError("bad_args", "The answer is secret and needs a seal.")
        return {"reply": self.seal.reply(answer)}

    def ticket(self, stream: str, args: dict, seconds: float = 30) -> str:
        """For the next connection of this session with the op term_attach (`attach`) or stream (`token`): it reaches
        STREAMS[stream](rctx, args, reader, writer), once. term_attach adds cols and rows to args."""
        return self.core.tickets.issue(self.sid, stream, args, seconds)

    def answer(self, data) -> None:
        """Only in STREAMS: writes an answer line. The first one opens the stream; an upload ends with a second. A
        VpcError raised before the first answer becomes its refusal; after it the connection just ends, and only an
        upload still says what went wrong, with refuse()."""
        self.respond({"ok": True, "data": data})

    async def pieces(self, writer: asyncio.StreamWriter, work) -> None:
        """A download whose size nobody knows, after answer({"size": None}): work(write) is the blocking function that
        makes the bytes, such as lambda write: files.zip_to(write, items). Only a whole one gets its end."""
        await send_pieces(writer, work)

    def refuse(self, error: VpcError) -> None:
        self.respond({"ok": False, "code": error.code, "msg": error.msg, "extra": error.extra})
