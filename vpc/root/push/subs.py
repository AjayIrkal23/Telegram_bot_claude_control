"""Who wants to hear what, and where (contracts 19.2, 19.3). It stands in the entry of the device in devices.json, so it
goes with the entry, whatever removes that."""
import hashlib
import re
from contextlib import suppress

from vpc.common import pcs
from vpc.common.protocol import VpcError

from ..auth.keys import public_key, raw
from .address import known

KINDS = {"access": True, "change": True, "job": True, "disk": True, "away": True, "forward": False}     # on at first?
_TIME = r"(?:[01]\d|2[0-3]):[0-5]\d"
_QUIET = re.compile(rf"({_TIME})-(?!\1)({_TIME})", re.A)


class Subs:
    def __init__(self, core):
        self.core, self.store, self.config = core, core.store, core.config

    @property
    def offered(self) -> dict:
        """The kinds of this PC. "away" only while there is another PC: one may join or leave while we run."""
        alone = not (pcs.peers() or pcs.others())
        return {kind: first for kind, first in KINDS.items() if not (
            (kind == "forward" and self.config.shared) or (kind == "away" and alone))}

    # what stands in devices.json, which a hand may have written

    def _sub(self, given: object) -> dict:
        """The three fields of a subscription, or a VpcError."""
        if not isinstance(given, dict) or set(given) != {"endpoint", "p256dh", "auth"}:
            raise VpcError("bad_args", "secret: endpoint, p256dh and auth.")
        public_key(raw(given["p256dh"], 65, "p256dh"))
        raw(given["auth"], 16, "auth")
        if not known(given["endpoint"], self.config.push_api):
            raise VpcError("refused", f"This browser uses a push service that {self.config.pc} does not know.")
        return dict(given)

    def of(self, device: str) -> dict | None:
        """{kinds, quiet, sub}, None when this device never switched notifications on or may have none."""
        entry = self.core.devices.all.get(device, {})
        found = entry.get("push")
        if not isinstance(found, dict) or not self._may(entry):
            return None
        kinds, quiet = found.get("kinds"), found.get("quiet")
        try:
            sub = self._sub(found.get("sub"))
        except VpcError:
            sub = None
        return {"kinds": [kind for kind in self.offered if isinstance(kinds, list) and kind in kinds],
                "quiet": quiet if isinstance(quiet, str) and _QUIET.fullmatch(quiet) else "", "sub": sub}

    @staticmethod
    def _may(entry: dict) -> bool:
        """Telegram's window can have no subscription, and a browser "only for today" shall leave none behind."""
        return entry["door"] == "web" and not entry["temp"]

    def _checked(self, device: str) -> None:
        if not self._may(self.core.devices.get(device)):
            raise VpcError("refused", "Only a browser or the installed app that stays connected gets notifications.")

    # what the device asks

    def state(self, device: str) -> dict:
        """The answer of push.get, without the key."""
        self._checked(device)
        mine = self.of(device) or {"kinds": None, "quiet": "", "sub": None}
        sub = mine["sub"] and hashlib.sha256(mine["sub"]["endpoint"].encode()).hexdigest()[:16]
        return {"sub": sub, "kinds": mine["kinds"], "quiet": mine["quiet"],
                "all": [{"kind": kind, "on": first} for kind, first in self.offered.items()]}

    def choose(self, device: str, kinds: list[str], quiet: str | None, given: dict) -> None:
        self._checked(device)
        if set(kinds) - set(self.offered):
            raise VpcError("bad_args", f"kinds: {self.config.pc} does not tell all of them.")
        if quiet and not _QUIET.fullmatch(quiet):
            raise VpcError("bad_args", "quiet: two different times, as 22:30-07:00.")
        now = self.of(device) or {"quiet": "", "sub": None}
        sub = self._sub(given) if given else now["sub"]
        with self.store.edit("devices") as new:
            if sub:                             # one browser connected twice hears everything once
                _drop(new, sub["endpoint"])
            new["devices"][device]["push"] = {
                "kinds": [kind for kind in self.offered if kind in kinds],
                "quiet": now["quiet"] if quiet is None else quiet, "sub": sub}

    def off(self, device: str) -> None:
        with self.store.edit("devices", closing=True) as new:
            new["devices"][device].pop("push", None)

    # who hears

    def who(self, kind: str, lost: bool = False) -> list[str]:
        """lost: also those who want it and have no subscription just now."""
        found = {device: self.of(device) for device in self.core.devices.all}
        return [device for device, mine in found.items() if mine and (lost or mine["sub"]) and kind in mine["kinds"]]

    def wanted(self) -> list[str]:
        return [kind for kind in self.offered if self.who(kind)]

    # what ends a subscription

    def holds(self, device: str, sub: dict) -> bool:
        return (self.of(device) or {}).get("sub") == sub

    def drop(self, endpoint: str) -> None:
        """The push service does not know it any more. The page brings a new one when it is next opened."""
        with suppress(VpcError):                        # a full disk: it holds in memory, and the others still hear
            with self.store.edit("devices", closing=True) as new:
                _drop(new, endpoint)

    def lapse(self) -> None:
        """Lock everything: nobody hears anything, what he has chosen stays."""
        if any(isinstance(entry.get("push"), dict) for entry in self.core.devices.all.values()):
            with self.store.edit("devices", closing=True) as new:
                _drop(new)


def _drop(devices: dict, endpoint: str | None = None) -> None:
    """Takes this subscription, or every one, off its device."""
    for entry in devices["devices"].values():
        push = entry.get("push")
        sub = push.get("sub") if isinstance(push, dict) else None
        if sub and (endpoint is None or (isinstance(sub, dict) and sub.get("endpoint") == endpoint)):
            push["sub"] = None
