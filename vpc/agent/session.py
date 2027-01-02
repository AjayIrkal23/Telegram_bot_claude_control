"""One browser after the handshake (contracts 5.4): its messages, its answers, and what ends with it."""
import asyncio
import logging

from aiohttp import WSMsgType

from ..common import registry
from ..common.protocol import CLOSE_NOT_ALLOWED, VpcError
from .access import Access
from .answers import changes
from .dispatch import failure
from .outbox import MESSAGE, Outbox, Socket, dump, parse

log = logging.getLogger("vpc.agent")
AT_ONCE = 32                            # requests of one browser that run side by side
USED = 5                                # seconds between two reports that somebody is there
STAYS = ("idle", "expired", "lock_all", "login")    # after these the browser stays connected
FORWARDED = {"passkey_options": (), "bio_enroll": ("seal",), "login_pass": ("host",)}
# What he has set in the app and a locked page needs: yes or no, never a text of his. All other keys, new ones too, wait
# for the unlock, because he may have typed a password into one. The page has the same list (web/src/core/net/state.ts).
WHILE_LOCKED = ("haptics", "files.awake")


class Session(Access):
    def __init__(self, app, ws: Socket, addr: str, origin: str):
        self.app, self.ws, self.addr, self.origin = app, ws, addr, origin
        self.out = Outbox(ws)
        self.opened_at = app.clock.now()
        self.sid: str | None = None
        self.device: dict = {"id": None, "label": "", "door": None, "phone": False}
        self.until: float | None = None         # when the unlock ends, or None while locked
        self.ready = False
        self.subs: dict = {}
        self.callbacks: list = []               # of ctx.on_lock outside a socket
        self._running: dict[asyncio.Task, bool] = {}        # task -> does it only look
        self._used = -1e9
        self._checking = False

    # what he sees

    def set_unlocked(self, until: float | None) -> None:
        was, self.until = self.unlocked, until
        if self.unlocked:
            self.blind = False
            if self.device.get("control") is False:     # an unlock that vpc-root allowed is the first control (25.4)
                self.device["control"] = True
        if was != self.unlocked and self.ready:
            if self.unlocked:
                self.out.put({"t": "prefs", "prefs": self.prefs()})
            self.app.topics.unlock_changed(self)
            self.greet()

    def prefs(self) -> dict:
        """What he has set in the app, as far as this browser may see it now."""
        return {key: value for key, value in self.app.prefs.items() if self.unlocked or key in WHILE_LOCKED}

    def greet(self) -> None:
        """What is under way, as far as this browser may see it now."""
        if self.unlocked or not self.needs_unlock("L"):
            self.app.changes.greet(self)
        if self.unlocked:
            self.app.jobs.greet(self)

    def used(self) -> None:
        """Somebody is there: the unlock goes on."""
        now = self.app.clock.mono()
        if self.sid and self.unlocked and now - self._used >= USED:
            self._used = now
            self.app.root.send("active", sid=self.sid)

    def tick(self) -> None:
        """vpc-root says when an unlock ends, and when the login does. Should a message be lost, the agent asks or
        ends it by itself."""
        now = self.app.clock.now()
        if self.until is not None and now > self.until + 1 and not self._checking:
            self._checking = True
            self.app.spawn(self._check_again())
        elif self.look_until is not None and not self.unlocked and now > self.look_until + 1:
            self.app.spawn(self.lock("login"))

    async def _check_again(self) -> None:
        looked = self.look_until is not None
        try:
            await self.allow("U")
        except VpcError:            # when the right to look ended with it, the reason is that (25.2)
            await self.lock("login" if looked and not self.looking else "expired", ran_out=True)
        finally:
            self._checking = False

    # what comes in

    async def serve(self) -> None:
        async for message in self.ws:
            if message.type != WSMsgType.TEXT:
                return
            if data := parse(message.data):
                self.take(data)

    def take(self, message: dict) -> None:
        kind, number = message.get("t"), message.get("id")
        if kind == "active":
            return self.used()
        if type(number) is not int or not 0 <= number < 2**53 or not isinstance(kind, str):
            return None
        if kind == "unsub":
            sub = self.subs.get(number)
            return self.app.topics.leave(sub) if sub else None
        if len(self._running) >= AT_ONCE:
            return self.refuse(number, VpcError("busy", "Too much at once."))
        looks = False
        rid = message.get("rid")
        if "rid" in message and not (isinstance(rid, str) and 0 < len(rid) <= 64):
            return self.refuse(number, VpcError("bad_args", "rid must be a short text."))
        if kind == "req":
            entry = registry.load().get(message.get("act")) if isinstance(message.get("act"), str) else None
            looks = bool(entry) and not entry["log"]
            work = self.app.dispatch.request(self, message.get("act"), message.get("args"))
        elif kind == "sub":
            work = self.app.topics.watch(self, number, message.get("topic"), message.get("args") or {})
        elif kind == "root":
            work = self.app.signed.act(self, message.get("body"), message.get("sig"))
        elif kind == "answer" and rid:
            work = self.app.answers.again(self.device["id"], rid)
        elif kind == "unlock":
            work = self._unlock(message.get("seal"))
        elif kind == "pass":
            work = self._pass(message.get("pass"))
        elif kind in FORWARDED:
            fields = {name: message[name] for name in FORWARDED[kind] if name in message}
            work = self.app.root.call(kind, sid=self.sid, **fields)
        else:
            return self.refuse(number, VpcError("bad_args", "Unknown message."))
        if rid and kind in ("req", "root") and changes(message, self.app.shared):     # noted: it is finished, once
            looks, work = False, self.app.answers.once(self.device["id"], rid, work)
        task = self.app.spawn(self._work(number, work, answers=kind != "sub"))
        self._running[task] = looks
        task.add_done_callback(self._running.pop)
        return None

    async def _pass(self, given) -> dict:
        """A newer pass of the PC where he signed in (25.3)."""
        data = await self.app.root.call("pass", sid=self.sid, **{"pass": given})
        self.look(data["look_until"])
        return data

    async def _unlock(self, seal) -> dict:
        data = await self.app.root.send("unlock", sid=self.sid, seal=seal)
        if data.get("unlocked_until") and not data.get("need"):
            self.app.device_unlocked(self.device["id"], data["unlocked_until"])
        return data

    async def _work(self, number: int, work, answers: bool) -> None:
        try:
            data = await work
            if answers:
                self.answer(number, data)
        except Exception as error:
            self.refuse(number, failure(error, self.app.pc, "a request"))

    # what goes out

    def answer(self, number: int, data) -> None:
        text = dump({"t": "res", "id": number, "ok": True, "data": data})
        if len(text) > MESSAGE:
            raise VpcError("failed", "This answer is too long to send.")
        self.out.put(text)

    def refuse(self, number: int, error: VpcError) -> None:
        message = {"t": "res", "id": number, "ok": False, "code": error.code, "msg": error.msg, "extra": error.extra}
        try:
            self.out.put(message)
        except (TypeError, ValueError):         # the page would wait for its answer until it gives up
            log.error("what goes with the refusal %s cannot be sent", error.code)
            self.out.put(message | {"extra": {}})

    # the end of the unlock and of the browser

    async def lock(self, reason: str, ran_out: bool = False) -> None:
        """The unlock of this browser is over. With `off`, `revoked` and a closed browser door the connection too.
        `ran_out`: nobody asked for it, its time was up. When its login has ended as well, it hears `login`."""
        if reason in STAYS and self.look_until is not None and not self.looking:
            reason = "login"
        # with `login` nothing goes on (contracts 8), else the idle lock and a time that is up leave his uploads
        running = reason == "login" or (reason != "idle" and not ran_out)
        if reason == "login":
            if self.blind and not self.unlocked:        # vpc-root and our own clock both say it
                return
            self.look(None)
            self.blind = True
        self.until = None
        if self.ready:
            self.out.put({"t": "locked", "reason": reason})
            self.app.topics.unlock_changed(self)
        self.app.relock.ended(self.device["id"])
        self.app.transfers.end(self.device["id"], running=running)
        await self.release()
        if reason not in STAYS:
            await self.close(CLOSE_NOT_ALLOWED)

    async def release(self) -> None:
        """Held keys, then the terminals and screens of this browser."""
        callbacks, self.callbacks = self.callbacks, []
        await self.app.sockets.end(self, callbacks)

    async def close(self, code: int) -> None:
        await self.out.flush()
        await self.ws.close(code=code)

    async def gone(self) -> None:
        """The connection is lost or closed. An action that changes something is finished, what only looks ends."""
        sid, self.sid, self.ready = self.sid, None, False
        self.out.stop()
        for sub in list(self.subs.values()):
            self.app.topics.leave(sub)
        for task, looks in list(self._running.items()):
            if looks:
                task.cancel()
        if sid:
            self.app.sessions.pop(sid, None)
            self.app.root.send("end", sid=sid)
            await self.release()
            self.app.relock.look()
