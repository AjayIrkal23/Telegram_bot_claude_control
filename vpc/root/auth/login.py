"""The web login (contracts 25.1, 25.2, 25.5): one name and password of one PC, in login.json. Only vpc-root ever sees
the password, and keeps an scrypt hash of it."""
import asyncio
import hashlib
import hmac
import json
import os

from vpc.common import passwords, pcs
from vpc.common.protocol import VpcError, lp

from .. import store
from ..config import APP
from . import houses, keys, pin
from .guesses import Window
from .web import BROWSERS, SYSTEMS

DAY = 86400
RUNNING, KNOWN_TOO = 4, 5       # one check runs and three wait; one more place for who we know
WRONG = "Name or password is wrong."
HELD = "This password lets nobody in any more. Set a new one in the app inside Telegram, or at the PC: sudo vpc login."
CLOSED = "The door for browsers is closed. Open it in the app inside Telegram."


def _derive(user: str, password: str, salt: bytes, n: int, r: int, p: int) -> bytes:
    """Name and password in one, so that a wrong name takes the time of a wrong password."""
    return hashlib.scrypt(lp("vpc1 login hash", user, password), salt=salt, n=n, r=r, p=p, maxmem=pin.MEMORY, dklen=32)


class Login:
    def __init__(self, core):
        self.core, self.config, self.clock = core, core.config, core.clock
        self.path = core.store.path("login")
        try:
            self.data = store.read(self.path) or {}
        except store.Broken:        # no web login and no trust until he sets it anew
            core.store.broken.append("login")
            store.Store.set_aside(self.path)
            self.data = {}
        self.window = Window(core.clock)
        self._lock, self._queued = asyncio.Lock(), 0      # its own: a PIN check never waits for a password

    def write(self, closing: bool = False, **changes) -> None:
        """closing: it only takes something away, so it holds in memory also when the disk refuses it."""
        new = {**self.data, "v": 1, **changes}
        try:
            store.write(self.path, json.dumps(new, separators=(",", ":")).encode())
        except VpcError:
            if closing:
                self.data = new
            raise
        self.data = new

    # what holds

    def belongs_to(self) -> str | None:
        """On a shared PC that belongs together with a PC of his alone there is no web login (29, line 25.1)."""
        peers = getattr(self.core, "peers", None)
        return peers.alone_with_mine() if self.config.shared and peers else None

    @property
    def is_set(self) -> bool:
        return bool(self.data.get("hash")) and not self.data.get("off") and not self.belongs_to()

    @property
    def first(self) -> str:
        """What a browser that signed in needs for its first control (25.4)."""
        return "pin" if self.data.get("control") == "pin" else "phone"

    def first_for(self, entry: dict) -> str | None:
        """For this device: None when it has control; with a pass always `phone` (25.3)."""
        if entry.get("control", True):
            return None
        return "phone" if "until" in (entry.get("login") or {}) else self.first

    def look_end(self, entry: dict) -> float | None:
        """Until when this device may look without an unlock, in Clock.now(); None when it may not."""
        login = entry.get("login")
        if not login or entry["door"] != "web":
            return None
        if "until" in login:        # it came with a pass of another PC
            end = login["until"] if self.core.passes.holds(login) else 0
        elif self.data.get("hash") and login.get("round") == self.data.get("round") and not self.belongs_to():
            days = self.config.switches
            end = min(login["used"] + days["login_unused_days"] * DAY, login["at"] + days["login_max_days"] * DAY)
        else:
            end = 0
        return end if end > self.clock.now() else None

    def look_until(self, entry: dict) -> int | None:
        return None if (end := self.look_end(entry)) is None else self.clock.to_wall(end)

    def state(self) -> dict:
        data, other = self.data, self.belongs_to()     # `user` stays: it says that a login stood here and has ended
        return {"set": bool(data.get("hash")) and not other, "user": data.get("user", ""), "since": data.get("since"),
                "control": self.first, "hold": data.get("hold") is not None, "key": self.core.passes.key,
                "shows": sorted(data.get("shows", {})), "trusts": (data.get("trusts") or {}).get("host"),
                "off": bool(data.get("off")), "closed_until": self.core.guesses.closed_until(), "belongs_to": other}

    def _answers(self) -> None:
        """Raises what a login gets whatever was typed."""
        if self.core.store.state["off"]:
            raise VpcError("door_closed", f"{APP} is turned off on {self.config.pc}.")
        if not self.core.store.state["door"]:
            raise VpcError("door_closed", CLOSED)
        if self.data.get("hold") is not None:
            raise VpcError("login_held", HELD)
        if self.data.get("off"):
            raise VpcError("door_closed", "The web login is switched off.")

    def _now_state(self) -> tuple:
        state = self.core.store.state
        return state["off"], state["door"], *(self.data.get(key) for key in ("round", "hold", "off", "hash"))

    async def attempt(self, nonce: str, pub: str, sig: str, browser: str, os: str, own: bool, seal: dict, addr: str,
                      origin: str, window: str | None = None) -> dict:
        core = self.core
        core.sessions.check_nonce(nonce, login=True)
        if browser not in BROWSERS or os not in SYSTEMS:
            raise VpcError("bad_args", "browser, os: not one of the list.")
        point, once = keys.raw(pub, 65, "pub"), keys.raw(nonce, 32, "nonce")
        if not keys.signed(point, sig, lp("vpc1 login try", self.config.host, once)):
            raise VpcError("bad_signature", "This browser could not prove itself.")
        given = core.key.open_login(seal, once, point)
        if not core.clock.synced():
            raise VpcError("clock_wrong", f"The clock of {self.config.pc} is not set yet. Try again in a minute, or "
                                          f"open {self.config.host} in a browser and take a code or a number.")
        self._answers()
        device = keys.device_id(point)
        entry = core.devices.all.get(device)
        signed_in_before = bool(entry and entry.get("login"))
        place = houses.house(addr)
        by_device = device if signed_in_before else None
        known = place in houses.lately(core.devices.all.values(), core.clock.now())
        in_window = not by_device and not known and self.window.fits(window, place)
        if not in_window:
            core.guesses.check(by_device, place, known)
        if self._queued >= (KNOWN_TOO if by_device or known or in_window else RUNNING):
            raise VpcError("busy", "Others are signing in just now. Try again in a few seconds.",
                           {"why": "queue", "until": core.clock.to_wall(core.clock.now() + 5)})
        stamp = None if in_window else core.guesses.count(by_device, place, known)     # on disk before the check
        before = self._now_state()
        self._queued += 1
        try:
            async with self._lock:
                right = await asyncio.get_running_loop().run_in_executor(
                    None, self._matches, given["user"], given["password"])
        finally:
            self._queued -= 1
        if self._now_state() != before:     # changed while the hash ran: the answer is that of the new state
            self._answers()
            right = False
        if not right or origin != f"https://{self.config.host}" or self.belongs_to():
            self._wrong(addr)
        core.guesses.right(by_device, place, stamp)
        name = f"{BROWSERS[browser]} on {SYSTEMS[os]}"
        now = core.clock.now()
        device = core.devices.enter(point, name, os, "web", control=False, origin=origin, temp=not own, browser=name,
                                    login={"at": now, "used": now, "round": self.data["round"]})["id"]
        core.devices.seen(device, addr, save=True)
        core.audit.write("login", {"browser": name}, device)
        if not signed_in_before:
            core.notices.signed_in(core.devices.all[device])
        return {"device": device}

    def _matches(self, user: str, password: str) -> bool:
        """In a thread. The hash is made also for a wrong name and while no password is set."""
        data = self.data
        user, password = passwords.name_of(user)[:64], passwords.text_of(password)
        cost = [data.get(key) or usual for key, usual in (("n", pin.N), ("r", pin.R), ("p", pin.P))]
        found = _derive(user, password[:129], bytes.fromhex(data.get("salt") or "00" * 16), *cost)
        same = hmac.compare_digest(found, bytes.fromhex(data.get("hash") or "00" * 32))
        return same and len(password) <= 128

    def _wrong(self, addr: str) -> None:
        self.core.audit.write("login_fail", {"addr": addr})
        if self.core.guesses.tell():
            self.core.notices.guessing()
        raise VpcError("wrong_login", WRONG)

    # setting it, and taking it away

    async def set(self, user: str, password: str, sid: str | None = None) -> None:
        """A new name and password. `sid`: whose entry stays; every other that came in with the password ends."""
        core = self.core
        if not core.pins.is_set:
            raise VpcError("need_pin_setup", "Set a PIN first.")
        if other := self.belongs_to():
            raise VpcError("refused", f"{self.config.pc} is used by others and belongs together with {other}: set "
                                      f"the web login on {other}.")
        mine = core.sessions.get(sid).device if sid else None
        user, password = passwords.name_of(user), passwords.text_of(password)
        if why := passwords.check(user, password, (self.config.pc, *(p.name for p in pcs.peers()))):
            raise VpcError("bad_args", why)
        salt, cost = os.urandom(16), (pin.N, pin.R, pin.P)
        found = await asyncio.get_running_loop().run_in_executor(None, _derive, user, password, salt, *cost)
        core.passes.make_key()
        changed, turn = bool(self.data.get("hash")), self.data.get("round", 0) + 1
        self.write(user=user, kdf="scrypt", n=cost[0], r=cost[1], p=cost[2], salt=salt.hex(), hash=found.hex(),
                   since=int(core.clock.wall()), round=turn, hold=None, off=False, control=self.first)
        core.guesses.clear()
        now = core.clock.now()
        self._end_entries("the password was changed", mine, {"at": now, "used": now, "round": turn})
        core.notices.login_changed({"what": "changed" if changed else "set", "round": turn})

    def off(self, why: str, sid: str | None = None) -> None:
        """The password opens nothing. `sid`: whose entry stays, without its login and with its control."""
        had = bool(self.data.get("hash"))
        mine = self.core.sessions.get(sid).device if sid else None
        try:
            self.write(closing=True, user="", salt="", hash="", off=True)
        finally:
            self._end_entries(why, mine, None)
        if had:
            self.core.notices.login_changed({"what": "switched off", "round": self.data.get("round", 0)})

    def control_by(self, way: str) -> None:
        self.write(control=way)
        self.core.notices.login_changed({"what": "changed", "round": self.data.get("round", 0)})

    def not_me(self, device: str | None, round: int | None = None) -> str:
        """25.5. `round`: that of the message which carried the button, so that an old one shuts no new password."""
        current = self.data.get("round", 0)
        round = current if round is None else round
        if current and round != current and self.data.get("hold") != round:
            return "old"
        shut = self.core.passes.shut(device)        # a PC that takes passes: that password is another PC's
        if not current or self.data.get("hold") == round:
            return "now" if shut else "already"
        try:
            self.write(closing=True, hold=current, round=current + 1)
        finally:
            self._end_entries("Not me", None, None)
            self.core.audit.write("signout", {"why": "Not me"}, device)
        return "now"

    def _end_entries(self, why: str, mine: str | None, renewed: dict | None) -> None:
        """Every entry that came in with the password goes, after the answer has left. `mine` stays, its login renewed
        or (None) dropped."""
        loop = asyncio.get_running_loop()
        for device, entry in list(self.core.devices.all.items()):
            if not entry.get("login") or "until" in entry["login"]:     # a pass is another PC's login
                continue
            if device == mine:
                self.core.devices.change(device, login=renewed)
            else:
                loop.call_soon(self.core.devices.let_go, device, why)
        # the sessions whose right to look has ended hear it, after the answer; unlocked ones are never cut for it
        loop.call_soon(self.core.sessions.look_ended)
