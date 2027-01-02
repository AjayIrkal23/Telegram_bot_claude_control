"""Connecting a browser by a number that he types on his phone (contracts 5.3). The commitment and the limits together
make the number strong: whoever stands in between has one try in 10^8 a request, and few requests."""
import hashlib
import hmac
import os

from vpc.common.protocol import VpcError, b64u, lp

from . import houses, keys
from .guesses import Door, Window

LIFE, TEN_MINUTES, HOUR, DAY = 300, 600, 3600, 86400
IN_TEN_MINUTES, A_DAY, AT_ONCE, FROM_ONE_PLACE = 20, 100, 10, 5
WRONG_NUMBERS, UNANSWERED = 3, 2
BROWSERS = {"chrome": "Chrome", "edge": "Edge", "firefox": "Firefox", "safari": "Safari", "other": "A browser"}
SYSTEMS = {"windows": "Windows", "macos": "macOS", "linux": "Linux", "android": "Android", "ios": "iPhone or iPad",
           "other": "an unknown system"}


class Request:
    def __init__(self, nonce: str, pub: bytes, commit: bytes, addr: str, origin: str, end: float):
        self.id, self.nonce_p = b64u(os.urandom(16)), os.urandom(32)
        self.nonce, self.pub, self.commit, self.addr, self.origin, self.end = nonce, pub, commit, addr, origin, end
        self.number = ""                        # known once the browser has shown its half
        self.name, self.os, self.own = "", "", False
        self.device: str | None = None          # approved


class Web:
    def __init__(self, core):
        self.core, self.config, self.clock, self.store = core, core.config, core.clock, core.store
        self._waiting: dict[str, Request] = {}
        self._door = Door(A_DAY, IN_TEN_MINUTES, AT_ONCE, FROM_ONE_PLACE)
        self._question: float | None = None     # since when the present question waits for his answer
        self._asked_for, self._boxes = False, {}        # he opened the door for it himself; the chat messages of it
        self.window = Window(core.clock)        # the 8 digits of the ten minutes that he opened

    @property
    def _state(self) -> dict:
        return self.store.state["web"]

    # when a browser may ask

    def stopped_until(self) -> float | None:
        """None: a new browser may ask. Else the end of the pause, inf when only the app ends it."""
        now, state = self.clock.now(), self._state
        if state["stop_until"] > now:           # three wrong numbers: opening the door does not shorten this hour
            return state["stop_until"]
        return float("inf") if state["hold"] and state["open_until"] <= now else None

    def _may_ask(self, origin: str) -> None:
        if self.store.state["off"] or not self.store.state["door"] or self.stopped_until() is not None:
            raise VpcError("door_closed", "New browsers may not ask now. Open the app on your phone, then Paired "
                                          "devices, then Connect a browser.")
        if origin not in self.config.origins:
            raise VpcError("refused", "This page may not talk to this PC.")

    # the steps of 5.3

    def begin(self, nonce: str, pub: str, commit: str, addr: str, origin: str, window: str | None = None) -> dict:
        self._may_ask(origin)
        self.core.sessions.check_nonce(nonce)
        point, commit_b, now = keys.raw(pub, 65, "pub"), keys.raw(commit, 32, "commit"), self.clock.now()
        keys.public_key(point)
        times = [t for t in self._state["times"] if now - abs(t) < (DAY if t > 0 else TEN_MINUTES)]
        here = houses.house(addr)
        if not self.window.fits(window, here):      # his own has places and counts of its own
            known = here in houses.lately(self.core.devices.all.values(), now)
            if gone := self._door.share(here, known, times, list(self._live().values()), now):
                self._gone(gone)
        with self.store.edit("state") as new:
            new["web"]["times"] = [*times, -now]        # below zero: it has not shown its half yet
        request = Request(nonce, point, commit_b, addr, origin, now + LIFE)
        self._waiting[request.id] = request
        self.core.sessions.keep_nonce(nonce, request.end)
        return {"req": request.id, "root_pub": b64u(self.core.key.public), "nonce_p": b64u(request.nonce_p)}

    def reveal(self, nonce: str, req: str, n_b: str, browser: str, os: str, own: bool, addr: str,
               origin: str) -> dict:
        self._may_ask(origin)
        request = self._live().get(req)
        if not request or request.number or request.nonce != nonce or request.origin != origin:
            raise VpcError("not_found", "This request has ended. Start again.")
        del self._waiting[req]                  # one try: it comes back only when everything fits
        if browser not in BROWSERS or os not in SYSTEMS:
            raise VpcError("bad_args", "browser, os: not one of the list.")
        half, host = keys.raw(n_b, 32, "n_b"), self.config.host
        commit = hashlib.sha256(lp("vpc1 web commit", host, request.pub, half)).digest()
        if not hmac.compare_digest(commit, request.commit):
            raise VpcError("refused", "The browser did not keep to what it had said. Start again.")
        both = lp("vpc1 web pair", host, request.pub, half, self.core.key.public, request.nonce_p)
        digest = hashlib.sha256(lp("vpc1 web number", both)).digest()
        request.number = f"{int.from_bytes(digest[:8], 'big') % 10**8:08d}"
        request.name, request.os, request.own = browser, os, own
        with self.store.edit("state") as new:
            new["web"]["times"] = [*new["web"]["times"], self.clock.now()]      # from here it counts for the day
        self._waiting[req] = request
        self.core.audit.write("web_ask", {"browser": self._name(request), "addr": addr})
        self._ask()
        return self._wait(request)

    def resume(self, nonce: str, req: str, sig: str, addr: str, origin: str) -> dict:
        """After a reload: the same browser, a new connection."""
        self.core.sessions.check_nonce(nonce)
        request = self._live().get(req)
        message = lp("vpc1 web resume", self.config.host, keys.raw(nonce, 32, "nonce"), req)
        if not request or not request.number or request.origin != origin \
                or not keys.signed(request.pub, sig, message):
            raise VpcError("not_found", "This request has ended. Start again.")
        request.nonce = nonce
        self.core.sessions.keep_nonce(nonce, request.end)
        if request.device:
            return {"req": req, "approved": True, "device": request.device}
        return self._wait(request)

    def approve(self, number: str, by: str, with_pin: bool) -> None:
        """The number that he typed. A wrong one is counted before it is looked at."""
        digits = "".join(c for c in number if c in "0123456789")
        if len(digits) != 8 or set(number) - set("0123456789 "):
            raise VpcError("bad_args", "The number has 8 digits.")
        let_in = [r for r in self._live().values() if r.device in self.core.devices.all]
        if any(hmac.compare_digest(r.number, digits) for r in let_in):
            return                              # typed twice (two phones, a retry): it is done already
        with self.store.edit("state", closing=True) as new:
            new["web"]["wrong"] += 1
            if new["web"]["wrong"] >= WRONG_NUMBERS:
                new["web"].update(wrong=0, stop_until=self.clock.now() + HOUR)
        fits = [r for r in self._live().values() if r.number and not r.device
                and hmac.compare_digest(r.number, digits)]
        if len(fits) != 1:
            if self._state["stop_until"] > self.clock.now():        # the third: whoever waits is sent away too
                self.drop_all()
            raise VpcError("not_found", "No browser shows this number. If you typed it correctly, somebody is in "
                                        "between: close that page.")
        with self.store.edit("state") as new:   # a number that fits is his: every pause ends
            new["web"].update(wrong=0, unanswered=0, stop_until=0, hold=False, open_until=0)
        request = fits[0]
        name = self._name(request)
        device = self.core.devices.enter(      # a browser that signed in gets control here, and keeps its login
            request.pub, name, request.os, "web", control=True, login=None, origin=request.origin,
            temp=not request.own, browser=name,
            pin_at=self.clock.now() if with_pin else 0)["id"]       # the PIN of today was typed for this very browser
        self.core.devices.seen(device, request.addr)
        request.device, self._question = device, None
        request.end = max(request.end, self.clock.now() + 60)       # let in at the last moment, it still gets in
        self.core.sessions.keep_nonce(request.nonce, request.end)
        self.core.sessions.unlock(device, "number")
        self.core.audit.write("web_approve", {"device": device, "browser": name}, by)
        self.core.notices.over()
        self.core.notices.web_added(name, device)
        self.core.emit({"event": "web_result", "req": request.id, "approved": True, "device": device})

    def deny(self, req: str) -> bool:
        """"Not me": whoever waits is sent away, and nobody asks again until he opens the door for it. True when the
        browser that asked had come in with the password: then that is shut too (25.5)."""
        request = self._waiting.get(req)
        try:
            with self.store.edit("state", closing=True) as new:
                new["web"].update(hold=True, open_until=0)
        finally:
            self.core.audit.write("web_deny", {"req": req})
            self.drop_all(delete=False)
        if not request:
            return False
        device = keys.device_id(request.pub)
        entry = self.core.devices.all.get(device)
        had_login = bool(entry and entry.get("login"))
        if request.device and entry:        # approved a moment ago: it is taken back
            self.core.devices.remove(device, "Not me")
        if had_login:
            self.core.login.not_me(device)
        return had_login

    def allow(self) -> dict:
        """The door opened from the app: ten minutes in which a browser may ask. What strangers have counted up is
        forgotten, and 8 digits say which browser is his."""
        with self.store.edit("state") as new:
            new["door"] = True
            new["web"].update(open_until=self.clock.now() + TEN_MINUTES, unanswered=0, times=[])
        self._door.asked.clear()
        stop = self.stopped_until()
        return {"asking": stop is None, "until": self.clock.to_wall(stop) if stop else None,
                "code": self.window.open()["code"]}

    def close(self) -> None:
        """He closes the door: every browser is out, also the connected ones."""
        try:
            with self.store.edit("state", closing=True) as new:
                new["door"] = False
                new["web"]["open_until"] = 0
        finally:
            self.drop_all()
            for entry in list(self.core.devices.all.values()):
                if entry["door"] == "web":
                    self.core.sessions.drop_device(entry["id"], "revoked")

    # what goes on by itself

    def _live(self) -> dict[str, Request]:
        now = self.clock.now()
        return {i: r for i, r in self._waiting.items() if r.end > now}

    def drop_all(self, delete: bool = True) -> None:
        """Nobody waits any more. delete: the question in the chat goes too."""
        for request in [r for r in self._waiting.values() if not r.device]:
            self._gone(request)
        self._question = None
        self.core.notices.over(delete)

    def _gone(self, request: Request) -> None:
        self._waiting.pop(request.id, None)
        if request.number and not request.device:
            self.core.emit({"event": "web_result", "req": request.id, "approved": False, "device": None})

    def sweep(self) -> None:
        now = self.clock.now()
        for request in [r for r in self._waiting.values() if r.end <= now]:
            self._gone(request)
        waiting = self._questions()
        if self._question is None or (waiting and now - self._question < LIFE):
            return
        # five minutes without an answer, also when browser after browser asks so that the question never ends
        self._question = now if waiting else None
        if not waiting:
            self.core.notices.over()
        if not self._asked_for and any(box["id"] for box in self._boxes.values()):      # Telegram took it
            with self.store.edit("state", closing=True) as new:
                new["web"]["unanswered"] += 1
                if new["web"]["unanswered"] >= UNANSWERED:
                    new["web"].update(unanswered=0, hold=True)

    def _questions(self) -> list[Request]:
        return [r for r in self._live().values() if r.number and not r.device]

    def _ask(self) -> None:
        """One message for all that wait; it shows the newest."""
        waiting, now = self._questions(), self.clock.now()
        if self._question is None:
            self._question, self._asked_for = now, self._state["open_until"] > now
        newest = waiting[-1]
        same = houses.same_as_phone(self.core.devices.all.values(), newest.addr, now)
        self._boxes = self.core.notices.asked({"req": newest.id, "browser": self._name(newest), "origin": newest.origin,
                                               "same": same, "others": len(waiting) - 1})

    @staticmethod
    def _name(request: Request) -> str:
        return f"{BROWSERS[request.name]} on {SYSTEMS[request.os]}"

    def _wait(self, request: Request) -> dict:
        return {"req": request.id, "expires": self.clock.to_wall(request.end)}
