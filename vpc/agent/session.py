"""One browser after the handshake (contracts 5.4): its messages, its answers, and what ends with it."""
import asyncio
import logging

from aiohttp import WSMsgType

from ..common import registry
from ..common.protocol import CLOSE_NOT_ALLOWED, VpcError
from .dispatch import failure
from .outbox import MESSAGE, Outbox, Socket, dump, parse

log = logging.getLogger("vpc.agent")
AT_ONCE = 32                            # requests of one browser that run side by side
USED = 5                                # seconds between two reports that somebody is there
STAYS = ("idle", "expired", "lock_all")     # after these the browser stays connected and shows the unlock sheet
FORWARDED = {"passkey_options": (), "passkey_register": ("cred_id", "spki", "alg", "client_data", "auth_data"),
             "bio_enroll": ("seal",)}
# What he has set in the app and a locked page needs: yes or no, never a text of his. All other keys, new ones too, wait
# for the unlock, because he may have typed a password into one. The page has the same list (web/src/core/net/state.ts).
WHILE_LOCKED = ("haptics", "files.awake")


class Session:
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

    # may he

    @property
    def unlocked(self) -> bool:
        return self.until is not None

    def needs_unlock(self, level: str) -> bool:
        return level != "L" or self.device["door"] != "tg"

    async def allow(self, level: str) -> None:
        """Asks vpc-root whether this device is unlocked now. Raises `locked`, or `need_pin_setup` without a PIN."""
        if not self.needs_unlock(level):
            return
        answer = await self.app.root.call("check", sid=self.sid)
        self.set_unlocked((answer.get("unlocked_until") or float("inf")) if answer.get("unlocked") else None)
        if not self.unlocked:
            if not (await self.app.root.call("hello")).get("pin_set"):
                raise VpcError("need_pin_setup", f"{self.app.pc} has no PIN yet.")
            raise VpcError("locked", f"{self.app.pc} is locked.")

    def set_unlocked(self, until: float | None) -> None:
        was, self.until = self.unlocked, until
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
        """vpc-root says when an unlock ends. Should that message be lost, the agent asks by itself."""
        if self.until is not None and self.app.clock.now() > self.until + 1 and not self._checking:
            self._checking = True
            self.app.spawn(self._check_again())

    async def _check_again(self) -> None:
        try:
            await self.allow("U")
        except VpcError:
            await self.lock("expired")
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
        if kind == "req":
            entry = registry.load().get(message.get("act")) if isinstance(message.get("act"), str) else None
            looks = bool(entry) and not entry["log"]
            work = self.app.dispatch.request(self, message.get("act"), message.get("args"))
        elif kind == "sub":
            work = self.app.topics.watch(self, number, message.get("topic"), message.get("args") or {})
        elif kind == "root":
            work = self.app.signed.act(self, message.get("body"), message.get("sig"))
        elif kind == "unlock":
            work = self._unlock(self.app.root.send("unlock", sid=self.sid, seal=message.get("seal")))
        elif kind in FORWARDED:
            fields = {name: message[name] for name in FORWARDED[kind] if name in message}
            work = self.app.root.call(kind, sid=self.sid, **fields)
        else:
            return self.refuse(number, VpcError("bad_args", "Unknown message."))
        task = self.app.spawn(self._work(number, work, answers=kind != "sub"))
        self._running[task] = looks
        task.add_done_callback(self._running.pop)
        return None

    async def _unlock(self, answer: asyncio.Future) -> dict:
        data = await answer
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
        self.out.put(dump({"t": "res", "id": number, "ok": False, "code": error.code, "msg": error.msg,
                           "extra": error.extra}))

    # the end of the unlock and of the browser

    async def lock(self, reason: str) -> None:
        """The unlock of this browser is over. With `off`, `revoked` and a closed browser door the connection too."""
        self.until = None
        if self.ready:
            self.out.put({"t": "locked", "reason": reason})
            self.app.topics.unlock_changed(self)
        self.app.relock.ended(self.device["id"])
        self.app.transfers.end(self.device["id"], running=reason not in ("idle", "expired"))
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
