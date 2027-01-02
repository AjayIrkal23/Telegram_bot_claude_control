"""The first messages of a browser (contracts 5.1 to 5.3, 25.2). Everything is decided by vpc-root; until it has said yes
this side keeps one small message at a time and starts nothing."""
from aiohttp import WSMsgType

from ..common import registry
from ..common.protocol import CLOSE_LOCKED_OUT, CLOSE_NO_AUTH, CLOSE_NOT_ALLOWED, CLOSE_RESTARTING, VpcError
from .config import page
from .env import os_name, system
from .outbox import parse

FIRST = 10                              # seconds for the next message, unless a number is waited for
# the messages, the fields that go on to vpc-root, and the name of the answer
FIELDS = {"auth": ("device", "sig", "platform", "init_data", "pub", "pass"),
          "pair": ("pub", "label", "platform", "mac", "init_data", "own"),
          "login": ("pub", "sig", "browser", "os", "own", "seal", "window"),
          "web_begin": ("pub", "commit", "window"),
          "web_reveal": ("req", "n_b", "browser", "os", "own"),
          "web_resume": ("req", "sig")}
ANSWERS = {"pair": "paired", "login": "signed_in", "web_begin": "web_challenge", "web_reveal": "web_wait",
           "web_resume": "web_wait"}


class Handshake:
    def __init__(self, session):
        self.session, self.app = session, session.app
        self.nonce = ""
        self.until = self.app.clock.mono() + FIRST
        self.req: str | None = None             # the browser pairing that this socket waits for

    async def run(self) -> bool:
        """True when the session is ready. Otherwise the browser has been told why and the socket is closed."""
        watch = self.app.spawn(self._watch())
        self.app.waiting.add(self)
        try:
            said = await self.app.root.call("nonce")
            self.nonce = said["nonce"]
            self.session.out.put({"t": "hello", "v": 1, "pc": self.app.pc, "host": self.app.config["host"],
                                  "nonce": self.nonce} | {key: said[key] for key in ("login", "root_pub") if key in said})
            while True:
                message = await self._next()
                if message is None:
                    return False
                if message.get("t") == "auth":
                    await self._auth(message)
                    return True
                await self._pairing(message)
        except VpcError as error:
            if not self.app.root.up:
                await self.session.close(CLOSE_RESTARTING)
                return False
            self.session.out.put({"t": "refused", "code": error.code, "msg": error.msg, "extra": error.extra})
            await self.session.close(CLOSE_LOCKED_OUT if error.code == "locked_out" else CLOSE_NOT_ALLOWED)
            return False
        finally:
            self.app.waiting.discard(self)
            watch.cancel()

    async def _watch(self) -> None:
        while (left := self.until - self.app.clock.mono()) > 0:
            await self.app.clock.sleep(min(left, 1))
        await self.session.close(CLOSE_NO_AUTH)

    async def _next(self) -> dict | None:
        received = await self.session.ws.receive()
        if received.type != WSMsgType.TEXT:
            return None
        message = parse(received.data)
        if message is None:
            raise VpcError("bad_args", "That was no message of the app.")
        return message

    def _fields(self, message: dict) -> dict:
        return {name: message[name] for name in FIELDS[message["t"]] if name in message} | {
            "nonce": self.nonce, "addr": self.session.addr, "origin": self.session.origin}

    async def _pairing(self, message: dict) -> None:
        kind = message.get("t")
        if not isinstance(kind, str) or kind not in ANSWERS:
            raise VpcError("bad_args", "The first message has to be a login.")
        if kind == "login":                     # a password waits its turn there; vpc-root answers or refuses
            self.until = float("inf")
        answer = await self.app.root.call(kind, **self._fields(message))
        soon = self.app.clock.mono() + FIRST
        self.until = soon if kind == "login" else max(self.until, soon)
        if "expires" in answer:                 # he has time to type the number until then
            self.until = self.app.clock.mono() + max(0, answer["expires"] - self.app.clock.now())
        self.req = answer.get("req") or self.req
        name = "web_result" if "approved" in answer else ANSWERS[kind]
        self.session.out.put({"t": name} | answer)

    def web_result(self, event: dict) -> None:
        """He has typed the number, or said no. The app now logs in over the nonce of this socket."""
        if event.get("req") == self.req:
            soon, approved = self.app.clock.mono() + FIRST, bool(event.get("approved"))
            self.until = max(self.until, soon) if approved else soon
            self.session.out.put({"t": "web_result", "req": self.req, "approved": approved,
                                  "device": event.get("device")})

    async def _auth(self, message: dict) -> None:
        session, app = self.session, self.app
        answer = await app.root.call("auth", **self._fields(message))
        self.until = float("inf")               # it is somebody we know: from here on this side takes its time
        session.ws.trusted()
        session.sid, session.device = answer["sid"], answer["device"]
        session.until = answer.get("unlocked_until")
        session.look(answer.get("look_until"))
        app.sessions[session.sid] = session             # from here on a lock reaches it
        app.known.add(session.addr, session.device["id"])
        caps = await app.dispatch.ask_caps()
        found = page(app.config)
        pages = [one for one in registry.PAGES if caps.get("gnome") is not False or one not in registry.DESKTOP_PAGES]
        more = {key: answer[key] for key in ("look_until", "first", "epoch") if key in answer}
        if session.device.get("own") is False:         # "only for today": the page keeps nothing
            more["temp"] = True
        session.out.put({"t": "ready", "sid": session.sid, "device": session.device, "unlocked_until": session.until,
                         "methods": answer.get("methods"), "pin_set": answer.get("pin_set"),
                         "root_pub": answer.get("root_pub"),
                         "pc": {"name": app.pc, "host": app.config["host"], "os": os_name(), "system": system(),
                                "shared": app.shared, "caa": bool(found.get("caa"))},
                         "pages": pages, "caps": caps, "switches": app.ctx.switches,
                         "registry": registry.for_pc(app.pc, app.shared), "prefs": session.prefs(),
                         "build": found.get("build") or ""} | more)
        session.ready = True
        session.greet()
