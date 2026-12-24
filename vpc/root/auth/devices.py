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

    def public(self, device: str) -> dict:
        entry = self.get(device)
        return {key: entry[key] for key in ("id", "label", "door", "phone")}

    def rows(self) -> list[dict]:
        found = sorted(self.all.values(), key=lambda e: -e["last_used"])
        return [{**self.public(e["id"]), "origin": e["origin"], "browser": e["browser"],
                 "last_used": self.clock.to_wall(e["last_used"])} for e in found]

    def add(self, pub: bytes, label: str, door: str, platform: str, origin: str, browser: str | None = None,
            temp: bool = False) -> str:
        """Pairs a key. One that was paired before starts anew: no token, no passkey, no old wrong PINs."""
        device, now = device_id(pub), self.clock.now()
        others = [e for e in self.all.values() if e["id"] != device]
        limit = self.core.config.switches["max_browsers"]
        if len(others) >= MAX or (door == "web" and sum(e["door"] == "web" for e in others) >= limit):
            raise VpcError("refused", "Too many devices are connected with this PC. Remove one first.")
        entry = {"id": device, "pub": b64u(pub), "door": door, "platform": platform, "phone": platform in PHONES,
                 "label": clean_label(label) or browser or "Device", "origin": origin, "browser": browser,
                 "temp": temp, "created": now, "last_used": now, "houses": {}, "pin_at": 0, "bio": None}
        with self.store.edit("devices") as new:
            _unlink(new, device)
            new["devices"][device] = entry
            new["removed"] = [d for d in new["removed"] if d != device]
        self.core.sessions.drop_device(device, "revoked")       # what an older pairing of this key had open
        return device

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

    def remove(self, device: str, why: str, by: str | None = None) -> None:
        """Out at once, whatever the disk says."""
        self.get(device)
        try:
            with self.store.edit("devices", closing=True) as new:
                _unlink(new, device)
                label = new["devices"].pop(device)["label"]
                new["removed"] = [*new["removed"], device][-REMEMBER:]
        finally:
            self.core.sessions.drop_device(device, "revoked")
        self.store.edit_quietly("state", lambda new: new["wrong"].pop(device, None))
        self.core.audit.write("remove", {"device": device, "label": label, "why": why}, by)

    def remove_browsers(self, by: str | None = None) -> None:
        for device in [e["id"] for e in self.all.values() if e["door"] == "web"]:
            self.remove(device, "every browser", by)

    def end_guests(self) -> None:
        """At the start: a browser that was let in for one session has none any more."""
        for entry in list(self.all.values()):
            if entry["temp"]:
                self.remove(entry["id"], "only for today")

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
                self.remove(entry["id"], why)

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
