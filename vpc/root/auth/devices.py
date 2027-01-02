"""The paired phones and browsers, their fingerprint tokens and passkeys (devices.json). Times are of Clock.now()."""
import hashlib
import hmac
import os

from vpc.common.protocol import VpcError, b64u

from . import houses
from .keys import device_id, raw

PHONES = ("android", "ios")
PLATFORMS = (*PHONES, "tdesktop", "weba", "webk", "browser")
MAX, REMEMBER = 60, 100
DAY, LONELY = 86400, 300


def clean_label(text: str) -> str:
    """One line of at most 40 characters: no control characters, nothing that turns the direction of the text."""
    return "".join(c for c in text if c.isprintable()).strip()[:40]


class Devices:
    def __init__(self, core):
        self.core, self.store, self.clock = core, core.store, core.clock
        if not self.store.devices["user_id"]:
            self.store.edit_quietly("devices", lambda new: new.update(user_id=b64u(os.urandom(32))))

    @property
    def all(self) -> dict[str, dict]:
        return self.store.devices["devices"]

    def get(self, device: str) -> dict:
        """The entry, or not_found."""
        if device not in self.all:
            raise VpcError("not_found", "That device is not connected with this PC.")
        return self.all[device]

    def label(self, device: str | None) -> str | None:
        return self.all[device]["label"] if device in self.all else None

    def controls(self, entry: dict) -> bool:
        """False for a browser that only signed in (25.2). An entry of before the web login has no such field."""
        return entry.get("control", True)

    def public(self, device: str) -> dict:
        entry = self.get(device)
        return {**{key: entry[key] for key in ("id", "label", "door", "phone")},
                "control": self.controls(entry), "own": not entry["temp"]}

    def rows(self) -> list[dict]:
        found = sorted(self.all.values(), key=lambda e: -e["last_used"])
        return [{**{key: e[key] for key in ("id", "label", "door", "phone", "origin", "browser")},
                 "last_used": self.clock.to_wall(e["last_used"]), "since": self.clock.to_wall(e["created"]),
                 "control": self.controls(e), "login": e.get("login") and
                 {key: self.clock.to_wall(e["login"][key]) for key in ("at", "used")}} for e in found]

    def enter(self, pub: bytes, label: str, platform: str, door: str, *, control: bool, login: dict | None,
              origin: str = "", temp: bool = False, pin_at: int | None = None, browser: str = "") -> dict:
        """The one way in for a code, Telegram, the password and a pass (30.1). The same key keeps its entry, which is
        changed in place: `control` only ever goes from false to true, `temp`, his label and passkey stay."""
        device, now = device_id(pub), self.clock.now()
        old = self.all.get(device)
        anew = old is not None and control and self.controls(old)   # connected again: no unlock and no finger of before
        if not old:
            self._make_room(door)
        entry = dict(old) if old else {
            "id": device, "pub": b64u(pub), "label": clean_label(label) or browser or "Device", "temp": temp,
            "created": now, "houses": {}, "pin_at": 0, "bio": None, "control": False, "login": None, "browser": None}
        entry.update(door=door, platform=platform, phone=platform in PHONES, origin=origin, last_used=now,
                     control=control or (bool(old) and self.controls(old)), login=login or entry.get("login"),
                     browser=browser or entry["browser"])
        if pin_at is not None:
            entry["pin_at"] = pin_at
        if anew:
            entry["bio"] = None
            entry.pop("push", None)         # 19.2: the subscription goes with a pairing anew
        with self.store.edit("devices") as new:
            if anew:
                _unlink(new, device)        # a code from his phone is the way back when the passkey is lost
            new["devices"][device] = entry
            if control:
                new["removed"] = [d for d in new["removed"] if d != device]
        if control:                 # his own proof: what was wrong before is forgotten, and a pass may look again
            self.store.edit_quietly("state", lambda new: new["wrong"].pop(device, None))
            self.core.passes.forget(device)
        if anew:
            self.core.sessions.drop_device(device, "revoked")       # what an older pairing of this key had open
        return entry

    def _make_room(self, door: str) -> None:
        """At a limit the entry without control that was not used for the longest time goes; none with control ever
        does. So strangers who have the password cannot fill the list."""
        limits = [(list(self.all.values()), MAX)]
        if door == "web":
            limits.append(([e for e in self.all.values() if e["door"] == "web"],
                           self.core.config.switches["max_browsers"]))
        for held, most in limits:
            there = [e for e in held if e["id"] in self.all]
            if len(there) < most:
                continue
            spare = [e for e in there if not self.controls(e)]
            if not spare or len(there) > most:      # a limit lowered below what there is: nobody new until he removes some
                raise VpcError("refused", "Too many devices are connected with this PC. Remove one first.")
            self.let_go(min(spare, key=lambda e: e["last_used"])["id"], "made room")

    def change(self, device: str, **values) -> None:
        with self.store.edit("devices") as new:
            new["devices"][device].update(values)

    def seen(self, device: str, addr: str | None = None, save: bool = False) -> None:
        """Used just now. Written down when a session begins or ends, not at every touch."""
        entry = self.all.get(device)
        if entry:
            entry["last_used"] = self.clock.now()
            if addr is not None:
                houses.add(entry, addr, self.clock.now())
            if save:
                self.store.edit_quietly("devices", lambda new: None)

    def remove(self, device: str, why: str, by: str | None = None, asked: bool = True) -> None:
        """Out at once, whatever the disk says. asked: he wanted it, so no pass of another PC brings it back."""
        label = self.get(device)["label"]
        if asked:
            try:
                self.core.passes.removed(device)
            except VpcError:            # it goes all the same; the disk says at the next thing that it is full
                pass
        try:
            with self.store.edit("devices", closing=True) as new:
                _unlink(new, device)
                del new["devices"][device]
                new["removed"] = [*new["removed"], device][-REMEMBER:]
        finally:
            self.core.sessions.drop_device(device, "revoked")
            self.core.audit.write("remove", {"device": device, "label": label, "why": why}, by)
        self.store.edit_quietly("state", lambda new: new["wrong"].pop(device, None))

    def let_go(self, device: str, why: str) -> None:
        """A removal that nobody asked for. A disk that takes nothing stops neither the start nor what goes on."""
        if device not in self.all:
            return
        try:
            self.remove(device, why, asked=False)
        except VpcError:        # it is out in memory; the next start finds it and lets it go again
            pass

    def remove_browsers(self, by: str | None = None) -> None:
        """The disk may refuse to note one: the others are out all the same, and he hears of it at the end."""
        failed = None
        for device in [e["id"] for e in self.all.values() if e["door"] == "web"]:
            try:
                self.remove(device, "every browser", by)
            except VpcError as error:
                failed = error
        if failed:
            raise failed

    def end_guests(self) -> None:
        """At the start: a browser that was let in for one session has none any more."""
        for entry in list(self.all.values()):
            if entry["temp"]:
                self.let_go(entry["id"], "only for today")

    def expired(self, entry: dict) -> str | None:
        """Why a browser's entry has come to its end by itself."""
        if entry["door"] != "web":
            return None
        limits, now = self.core.config.switches, self.clock.now()
        if entry["temp"]:
            if now - entry["created"] >= limits["unlock_hours"] * 3600:
                return "only for today"
            waiting = now - entry["created"] < LONELY           # approved, and on its way in
            return None if waiting or self.core.sessions.of_device(entry["id"]) else "only for today"
        if now - entry["last_used"] >= limits["web_unused_days"] * DAY:
            return "not used for long"
        return "too old" if now - entry["created"] >= limits["web_max_days"] * DAY else None

    def sweep(self) -> None:
        for entry in list(self.all.values()):
            if why := self.expired(entry):
                self.let_go(entry["id"], why)

    # fingerprint: vpc-root keeps only the SHA-256 of a token

    def has_token(self, device: str) -> bool:
        bio, days = self.all[device]["bio"], self.core.config.switches["bio_days"]
        return bool(bio) and self.clock.now() - bio["since"] < days * DAY

    def new_token(self, device: str) -> str:
        """The first token, after the PIN; it and those that follow it last bio_days together."""
        token = os.urandom(32)
        self.change(device, bio={"since": self.clock.now(), "hashes": [_hash(token)]})
        return b64u(token)

    def use_token(self, device: str, given: str, renew: bool) -> str | None:
        """Checks a token. renew: the next one is made; the one before it works until the next one was used."""
        wrong = VpcError("wrong_token", "The fingerprint is not known here any more. Use the PIN.")
        bio = self.all[device]["bio"]
        try:
            digest = _hash(raw(given, 32, "bio"))
        except VpcError:
            raise wrong from None
        if not self.has_token(device) or not any([hmac.compare_digest(digest, known) for known in bio["hashes"]]):
            raise wrong
        token = os.urandom(32) if renew else None
        if renew:
            hashes = [digest, _hash(token)]
        else:                           # used for an action: the one before it is over, one after it may be on its way
            hashes = bio["hashes"][bio["hashes"].index(digest):]
        if hashes != bio["hashes"]:
            self.change(device, bio={"since": bio["since"], "hashes": hashes})
        return b64u(token) if token else None

    def forget_tokens(self, only: str | None = None) -> None:
        if any(e["bio"] for e in self.all.values() if only in (None, e["id"])):
            with self.store.edit("devices", closing=True) as new:
                for entry in new["devices"].values():
                    if only in (None, entry["id"]):
                        entry["bio"] = None

    # passkeys: one belongs to him, not to one browser, because his password manager carries it along

    def passkeys(self, rp: str) -> dict[str, dict]:
        return {i: e for i, e in self.store.devices["passkeys"].items() if e["rp"] == rp}

    def has_passkey(self, device: str) -> bool:
        return any(device in e["devices"] for e in self.store.devices["passkeys"].values())

    def link_passkey(self, device: str, cred: str, values: dict) -> None:
        """This browser uses that passkey from now on. values: the whole entry of a new one, or its new count."""
        with self.store.edit("devices") as new:
            entry = new["passkeys"].setdefault(cred, {"devices": []})
            entry.update(values)
            if device not in entry["devices"]:
                entry["devices"].append(device)


def _hash(token: bytes) -> str:
    return hashlib.sha256(token).hexdigest()


def _unlink(devices: dict, device: str) -> None:
    """Takes the device off its passkeys; one that no browser uses any more goes too."""
    for cred, entry in list(devices["passkeys"].items()):
        entry["devices"] = [d for d in entry["devices"] if d != device]
        if not entry["devices"]:
            del devices["passkeys"][cred]
