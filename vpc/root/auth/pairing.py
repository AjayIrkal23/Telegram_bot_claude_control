"""The first two steps of a browser connection: pairing a new device with a code (contracts 5.2) and `auth` (5.1)."""
import base64
import hashlib
import hmac
import os

from vpc.common.protocol import VpcError, b64u, lp

from ..config import APP
from . import houses, keys, telegram
from .devices import PLATFORMS

CODE_LIFE, CODE_TRIES, PLACES = 300, 3, 1000
FAILS_AN_HOUR = 30


class Pairing:
    def __init__(self, core):
        self.core, self.config, self.clock = core, core.config, core.clock
        self._code: list | None = None          # [secret, when it ends, {place: tries left}]
        self._fails: list[float] = []
        self._left_out = 0
        if core.key.fresh and core.devices.all:     # they pinned the old key: every pairing broke, so he is told
            core.store.broken.append("root_key")

    # the code

    def new_code(self) -> dict:
        """One at a time: a new code ends the one before."""
        secret, end = os.urandom(16), self.clock.now() + CODE_LIFE
        self._code = [secret, end, {}]
        return {"code": base64.b32encode(secret).decode().rstrip("="), "expires": self.clock.to_wall(end)}

    def drop_code(self) -> None:
        self._code = None

    def _try_code(self, place: str, mac: bytes, message: bytes) -> bytes:
        """The secret of the code. A try is counted before it is looked at; the right one uses up nothing here.
        place: his phone comes with Telegram's signature and has three tries of its own; a browser has those of its
        address. Strangers can spend theirs within a second, but not his: the code has 128 bits, so their number adds
        nothing to its strength."""
        tries = self._code[2] if self._code else {}
        if not self._code or self._code[1] <= self.clock.now() or tries.get(place, CODE_TRIES) <= 0:
            raise VpcError("refused", "There is no code to connect with, or it has run out. Make a new one.")
        secret, left = self._code[0], tries.pop(place, CODE_TRIES) - 1
        tries[place] = left
        while len(tries) > PLACES:              # the one that was silent the longest
            del tries[next(iter(tries))]
        if not hmac.compare_digest(hmac.new(secret, message, hashlib.sha256).digest(), mac):
            raise VpcError("refused", f"wrong code, {left} tries left" if left != 1 else "wrong code, 1 try left",
                           {"tries_left": left})
        del tries[place]
        return secret

    def _page(self, origin: str) -> None:
        if origin not in self.config.origins:
            raise VpcError("refused", "This page may not talk to this PC.")

    def _open(self) -> None:
        if self.core.store.state["off"]:
            raise VpcError("door_closed", f"{APP} is turned off on {self.config.pc}.")

    def _browsers_open(self) -> None:
        if not self.core.store.state["door"]:
            raise VpcError("door_closed", "The door for browsers is closed. Open it in the app inside Telegram.")

    def pair(self, nonce: str, pub: str, label: str, platform: str, mac: str, addr: str, origin: str,
             init_data: str | None = None, own: bool = True) -> dict:
        """A page in Telegram sends init_data and becomes a `tg` device; without it, it is a browser.
        own: False for a computer that is not his; its entry goes with its last connection."""
        self._open()
        self.core.sessions.check_nonce(nonce)
        self._page(origin)
        point = keys.raw(pub, 65, "pub")
        keys.public_key(point)
        if platform not in PLATFORMS:
            raise VpcError("bad_args", "platform: not one of the list.")
        given = keys.raw(mac, 32, "mac")
        if init_data is None:
            self._browsers_open()
        else:
            telegram.verify(init_data, self.config, self.clock.signed(), telegram.AGE_PAIR)
        host, door = self.config.host, "web" if init_data is None else "tg"
        try:
            secret = self._try_code("Telegram" if door == "tg" else houses.house(addr), given,
                                    lp("vpc1 pair", host, point))
        except VpcError as error:
            self.failed("pair", error.msg)
            raise
        device = self.core.devices.enter(point, label, platform, door, control=True, login=None, origin=origin,
                                         temp=not own, pin_at=0)["id"]
        self.drop_code()                # once; but a full list or disk above has not cost him the code
        self.core.devices.seen(device, addr)
        name = self.core.devices.label(device)
        self.core.audit.write("pair", {"label": name, "platform": platform, "by": "code"}, device)
        self.core.notices.paired(name, platform)
        root = self.core.key.public
        answer = hmac.new(secret, lp("vpc1 pair ok", host, point, root), hashlib.sha256).digest()
        return {"device": device, "root_pub": b64u(root), "mac": b64u(answer)}

    # auth

    def auth(self, nonce: str, device: str, sig: str, platform: str, addr: str, origin: str,
             init_data: str | None = None, pub: str | None = None, passed: str | None = None) -> dict:
        """pub and passed: a browser that signed in at another PC (25.3)."""
        try:
            self._open()
            self.core.sessions.check_nonce(nonce, use=True)
            if passed is None:
                entry = self._known(nonce, device, sig, origin, init_data)
            else:
                entry = self._by_pass(nonce, device, sig, origin, pub, passed)
        except VpcError as error:
            self.failed("auth", error.code, device if device in self.core.devices.all else None)
            raise
        login = self.core.login
        if login.look_end(entry) is not None and "until" not in entry["login"]:       # he uses it: 30 days anew
            entry["login"] = {**entry["login"], "used": self.clock.now()}
        session = self.core.sessions.begin(device, entry["door"], origin)
        self.core.devices.seen(device, addr, save=True)
        self.core.audit.write("auth", {"door": entry["door"], "platform": platform}, device)
        return {"sid": session.sid, "device": self.core.devices.public(device), "epoch": session.epoch,
                "unlocked_until": self.core.sessions.until_wall(device), "methods": self.methods(device),
                "look_until": login.look_until(entry), "first": login.first_for(entry), "pin_set": self.core.pins.is_set,
                "root_pub": b64u(self.core.key.public)}

    def _by_pass(self, nonce: str, device: str, sig: str, origin: str, pub: str | None, passed: str) -> dict:
        """A browser that shows a pass of the login PC. One that this PC does not know gets an entry that may only
        look, unless he removed it here."""
        entry = self.core.devices.all.get(device)
        if not entry and self.core.passes.was_removed(device):
            raise VpcError("revoked", f"This browser was removed at {self.config.pc}.")
        point = keys.raw(entry["pub"]) if entry else keys.raw(pub, 65, "pub")
        self._page(origin)
        self._browsers_open()
        message = lp("vpc1 auth", self.config.host, keys.raw(nonce, 32, "nonce"))
        if keys.device_id(point) != device or not keys.signed(point, sig, message) \
                or (entry and (entry["origin"] != origin or entry["door"] != "web")):
            raise VpcError("bad_signature", "This device could not prove itself.")
        taken = self.core.passes.take(passed, point, origin)
        if entry is None:
            now = self.clock.now()
            self.core.devices.enter(point, taken["name"], taken["os"], "web", control=False, origin=origin,
                                    temp=not taken["own"], browser=taken["name"],
                                    login={"at": now, "used": now, "round": taken["round"], "until": taken["until"],
                                           "only": True})
        else:
            self.core.passes.keep(entry, taken)
        return self.core.devices.all[device]

    def _known(self, nonce: str, device: str, sig: str, origin: str, init_data: str | None) -> dict:
        entry = self.core.devices.all.get(device)
        if not entry:
            removed = device in self.core.store.devices["removed"]
            raise VpcError("revoked" if removed else "unknown_device", "This device is not connected with this PC.")
        message = lp("vpc1 auth", self.config.host, keys.raw(nonce, 32, "nonce"))
        self._page(origin)
        if not keys.signed(keys.raw(entry["pub"]), sig, message) or entry["origin"] != origin:
            raise VpcError("bad_signature", "This device could not prove itself.")
        if entry["door"] == "tg":
            telegram.verify(init_data, self.config, self.clock.signed(), telegram.AGE_AUTH)
        else:
            self._browsers_open()
        if why := self.core.devices.expired(entry):
            self.core.devices.remove(device, why, asked=False)
            raise VpcError("revoked", "This browser was connected for a limited time. Connect it again.")
        if (entry.get("login") or {}).get("only") and self.core.login.look_end(entry) is None:
            raise VpcError("pass_refused", "Sign in again at the other PC.", {"why": "old"})
        return entry

    def failed(self, what: str, why: str, device: str | None = None) -> None:
        """One line in the log for each, but strangers must not be able to fill the disk with them."""
        now = self.clock.now()
        self._fails = [t for t in self._fails if now - t < 3600]
        if len(self._fails) >= FAILS_AN_HOUR:
            self._left_out += 1
            return
        self._fails.append(now)
        more = {"more": self._left_out} if self._left_out else {}
        self._left_out = 0
        self.core.audit.write("auth_fail", {"what": what, "why": why, **more}, device)

    def methods(self, device: str) -> list[str]:
        """How this device may unlock now."""
        if not self.core.pins.is_set:
            return []
        if self.core.devices.has_passkey(device):
            return ["passkey"]
        if self.core.store.state["pin_off"]:
            return []
        return ["pin", "bio"] if self.core.devices.has_token(device) else ["pin"]
