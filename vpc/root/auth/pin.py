"""The PIN (contracts 7). A try is counted and on the disk before it is checked, and one check runs at a time: twenty
at once, or a service that is killed in between, bring nobody a try more."""
import asyncio
import hashlib
import hmac
import json
import os

from vpc.common.protocol import VpcError

from .. import store

N, R, P, MEMORY = 131072, 8, 1, 256 * 1024 * 1024
PAUSE_AFTER, REMOVE_AFTER, PC_LIMIT = 5, 10, 20
PAUSE, DAY = 900, 86400
FIRST_WRONG = 3         # of a browser that never had a right PIN
OFF = "Too many wrong PINs on this PC. Run `sudo vpc pin` there to set a new one."
LOST = "The PIN of {} cannot be read. Run `sudo vpc pin` there to set a new one."


def rules(pin: object) -> str:
    """The new PIN, or why not."""
    if not isinstance(pin, str) or not 6 <= len(pin) <= 32 or not pin.isprintable():
        raise VpcError("bad_args", "A PIN has 6 to 32 characters.")
    if not pin.isascii():                       # the pad on the phone has nothing else (contracts 7)
        raise VpcError("bad_args", "Only what an ordinary keyboard types: the pad on the phone has nothing else.")
    if len(set(pin)) == 1:
        raise VpcError("bad_args", "Not the same character over and over.")
    if {ord(b) - ord(a) for a, b in zip(pin, pin[1:])} in ({1}, {-1}):
        raise VpcError("bad_args", "Not a straight run such as 123456.")
    return pin


def make(pin: str) -> dict:
    salt = os.urandom(16)
    return {"kdf": "scrypt", "n": N, "r": R, "p": P, "salt": salt.hex(), "hash": _derive(pin, salt, N, R, P).hex()}


def _derive(pin: str, salt: bytes, n: int, r: int, p: int) -> bytes:
    return hashlib.scrypt(pin.encode("utf-8", "surrogatepass"), salt=salt, n=n, r=r, p=p, maxmem=MEMORY, dklen=32)


def whole(entry: dict) -> bool:
    """Whether it has the form that make() writes, so that a PIN can match it at all."""
    try:
        return entry["kdf"] == "scrypt" and len(bytes.fromhex(entry["hash"])) == 32 \
            and len(bytes.fromhex(entry["salt"])) >= 16 \
            and all(type(entry[cost]) is int for cost in ("n", "r", "p")) and entry["n"] >= 2**14
    except (KeyError, TypeError, ValueError):
        return False


def matches(entry: dict, pin: str) -> bool:
    """False also for an entry that cannot be read."""
    if not whole(entry):
        return False
    try:
        found = _derive(pin, bytes.fromhex(entry["salt"]), entry["n"], entry["r"], entry["p"])
        return hmac.compare_digest(found, bytes.fromhex(entry["hash"]))
    except (TypeError, ValueError, OverflowError):
        return False


class Pins:
    def __init__(self, core):
        self.core, self.store = core, core.store
        self._lock = asyncio.Lock()
        self.path = self.store.path("pin")
        try:
            self._entry = store.read(self.path)
        except store.Broken:
            self._entry = {}            # there is a PIN, and nothing matches it
        if self._entry is None and self.store.state["pin_known"]:
            self._entry = {}            # it is lost: not a reason to let a paired device choose a new one
        elif self._entry is not None and not self.store.state["pin_known"]:
            self.store.edit_quietly("state", lambda new: new.update(pin_known=True))
        if self._entry is not None and not whole(self._entry):
            self._entry = {}
            self.store.broken.append("pin")     # main.py tells him, as for the other notes of ours

    @property
    def is_set(self) -> bool:
        return self._entry is not None

    def ready(self, device: str) -> None:
        """Whether this device may prove itself at all now."""
        if not self.is_set:
            raise VpcError("need_pin_setup", f"{self.core.config.pc} has no PIN yet.")
        until = self.store.state["wrong"].get(device, {}).get("until", 0)
        if until > self.core.clock.now():
            raise self._wait(until)

    def _wait(self, until: float) -> VpcError:
        return VpcError("locked_out", "Too many wrong PINs. This device has to wait.",
                        {"until": self.core.clock.to_wall(until)})

    def usable(self) -> None:
        """PIN and fingerprint; a passkey goes on."""
        if self.store.state["pin_off"]:
            raise VpcError("locked_out", OFF, {"until": None})

    async def check(self, device: str, pin: str) -> None:
        """Returns when the PIN is right; wrong_pin or locked_out otherwise."""
        async with self._lock:
            self.core.devices.get(device)       # what was sent along with the tenth wrong one is no try any more
            self.ready(device)
            self.usable()
            if not self._entry:     # nothing can match: a try is not counted, or the right PIN would remove his phone
                raise VpcError("locked_out", LOST.format(self.core.config.pc), {"until": None})
            count = self._count(device)
            # a thread: scrypt takes a quarter of a second. Cancelled or killed from here on, the try stays counted
            right = await asyncio.get_running_loop().run_in_executor(None, matches, self._entry, pin)
            self.core.devices.get(device)       # removed meanwhile: it does not hear whether the PIN was right
            if right:
                self._right(device)
                return
        self._wrong(device, count)

    async def check_new(self, device: str, pin: str) -> None:
        """The first PIN of a browser that only signed in (25.4): a few tries of its own, and none of them in the count
        of the PC, so that somebody with the password cannot switch off his PIN."""
        async with self._lock:
            self.core.devices.get(device)
            self.ready(device)
            self.usable()
            if not self._entry:
                raise VpcError("locked_out", LOST.format(self.core.config.pc), {"until": None})
            tries = self.core.guesses.first_try(device)     # counted before the check, and need_phone past the limit
            right = await asyncio.get_running_loop().run_in_executor(None, matches, self._entry, pin)
            self.core.devices.get(device)
            if right:
                self.core.guesses.first_right(device)
                return
        self.core.audit.write("unlock_fail", {"by": "pin", "count": tries}, device)
        if tries >= FIRST_WRONG:
            self.core.notices.lockout(f"{FIRST_WRONG} wrong PINs from {self.core.devices.label(device)}; it was "
                                      "removed.")
            self.core.devices.remove(device, "wrong PINs")
            raise VpcError("locked_out", f"{FIRST_WRONG} wrong PINs: this browser was removed.", {"until": None})
        raise VpcError("wrong_pin", "Wrong PIN.", {"tries_left": FIRST_WRONG - tries})

    def _count(self, device: str) -> int:
        now = self.core.clock.now()
        with self.store.edit("state", closing=True) as new:
            entry = new["wrong"].setdefault(device, {"count": 0, "until": 0})
            entry["count"] += 1
            if entry["count"] % PAUSE_AFTER == 0:
                entry["until"] = now + PAUSE
            new["wrong_pc"] = [w for w in new["wrong_pc"] if now - w[0] < DAY] + [[now, device]]
            new["pin_off"] = len(new["wrong_pc"]) >= PC_LIMIT
        return entry["count"]

    def _right(self, device: str) -> None:
        """Forgets what this device had wrong, not what others tried."""
        with self.store.edit("state") as new:
            new["wrong"].pop(device, None)
            new["wrong_pc"] = [w for w in new["wrong_pc"] if w[1] != device]
            new["pin_off"] = False

    def _wrong(self, device: str, count: int) -> None:
        core, label = self.core, self.core.devices.label(device)
        core.audit.write("unlock_fail", {"by": "pin", "count": count}, device)
        if self.store.state["pin_off"]:
            core.notices.lockout(f"{PC_LIMIT} wrong PINs on {core.config.pc} within a day. PIN and fingerprint are off "
                                 "until somebody runs `sudo vpc pin` there.")
        if count >= REMOVE_AFTER:
            core.notices.lockout(f"{REMOVE_AFTER} wrong PINs from {label}; it was removed.")
            core.devices.remove(device, "wrong PINs")
            raise VpcError("locked_out", f"{REMOVE_AFTER} wrong PINs: this device was removed.", {"until": None})
        if count == PAUSE_AFTER:
            core.notices.lockout(f"{PAUSE_AFTER} wrong PINs from {label}; it waits {PAUSE // 60} minutes.")
            raise self._wait(self.store.state["wrong"][device]["until"])
        self.usable()
        raise VpcError("wrong_pin", "Wrong PIN.", {"tries_left": -count % PAUSE_AFTER})

    async def set(self, pin: object, first: bool = False) -> None:
        """A new PIN for this PC. first: only while there is none. Every lock-out ends, every fingerprint token dies."""
        pin, before = rules(pin), self._entry
        async with self._lock:
            if first and self.is_set:
                raise VpcError("refused", f"{self.core.config.pc} has a PIN already.")
            if self._entry is not before:       # the PIN that he proved is over: who knows only that one sets none
                raise VpcError("refused", "The PIN was changed at the same moment. Try again.")
            entry = await asyncio.get_running_loop().run_in_executor(None, make, pin)
            self.core.devices.forget_tokens()   # first: a cut here must not leave old fingerprints with a new PIN
            store.write(self.path, json.dumps(entry).encode())
            self._entry = entry
            try:
                with self.store.edit("state", closing=True) as new:
                    new.update(pin_known=True, pin_off=False, wrong={}, wrong_pc=[])
            except VpcError:                    # the new PIN holds already: "failed" would send him back to the old one
                pass
        self.core.notices.pin_set({"what": "set" if before is None else "changed"})
