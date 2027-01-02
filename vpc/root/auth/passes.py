"""Passes (contracts 25.3): the login PC signs that a browser of his may look at another PC for an hour. No password
and nothing made from one leaves the login PC. Also which devices he removed, so that no pass brings them back."""
import asyncio
import json

from cryptography.hazmat.primitives import hashes, serialization
from cryptography.hazmat.primitives.asymmetric import ec
from cryptography.hazmat.primitives.asymmetric.utils import decode_dss_signature

from vpc.common import pcs
from vpc.common.protocol import VpcError, b64u, lp, unb64u

from .. import store
from . import keys
from .web import SYSTEMS

LIFE, AHEAD = 3600, 60
KEPT, GONE_FOR = 200, 180 * 86400


class Passes:
    def __init__(self, core):
        self.core, self.config, self.clock = core, core.config, core.clock
        self.path = core.store.path("login_key").with_suffix(".pem")
        try:
            self._key = serialization.load_pem_private_key(self.path.read_bytes(), None)
        except (OSError, ValueError, TypeError):
            self._key = None

    @property
    def key(self) -> str:
        """b64u of the public login key, "" without one."""
        if not self._key:
            return ""
        return b64u(self._key.public_key().public_bytes(serialization.Encoding.X962,
                                                        serialization.PublicFormat.UncompressedPoint))

    def make_key(self) -> None:
        """At the first password, and never again while the file can be read."""
        if not self._key:
            key = ec.generate_private_key(ec.SECP256R1())
            store.write(self.path, key.private_bytes(serialization.Encoding.PEM, serialization.PrivateFormat.PKCS8,
                                                     serialization.NoEncryption()))
            self._key = key

    # the login PC

    def give(self, sid: str, host: str) -> dict:
        core, login = self.core, self.core.login
        session = core.sessions.get(sid)
        entry = core.devices.get(session.device)
        if core.sessions.until(session.device) is None and login.look_end(entry) is None:
            raise VpcError("locked", "Sign in again.")
        if not core.clock.synced():
            raise VpcError("clock_wrong", f"The clock of {self.config.pc} is wrong.")
        root_pub = login.data.get("shows", {}).get(host)
        if not root_pub or not login.is_set or login.data.get("hold") is not None or self.config.shared:
            raise VpcError("not_shown", f"{self.config.pc} gives no pass for that PC.")
        issued = int(core.clock.wall())
        said = json.dumps({"v": 1, "host": host, "pub": entry["pub"], "name": entry["browser"] or entry["label"],
                           "os": entry["platform"] if entry["platform"] in SYSTEMS else "other",
                           "own": not entry["temp"], "round": login.data["round"], "iat": issued},
                          separators=(",", ":")).encode()
        r, s = decode_dss_signature(self._key.sign(lp("vpc1 pass", said), ec.ECDSA(hashes.SHA256())))
        sig = r.to_bytes(32, "big") + s.to_bytes(32, "big")
        return {"pass": f"{b64u(said)}.{b64u(sig)}", "root_pub": root_pub, "until": issued + LIFE}

    def show(self, host: str, root_pub: str | None) -> None:
        """The PCs that get passes. None: no longer."""
        shows = dict(self.core.login.data.get("shows", {}))
        if root_pub is None:
            shows.pop(host, None)
        else:
            if self.config.shared:
                raise VpcError("refused", f"{self.config.pc} is used by others; no other PC takes a pass of it.")
            keys.public_key(keys.raw(root_pub, 65, "root_pub"))
            shows[host] = root_pub
        self.core.login.write(closing=root_pub is None, shows=shows)

    # the PC that takes them

    def trust(self, host: str, key: str, on: bool) -> None:
        login = self.core.login
        now = login.data.get("trusts")
        if on:
            keys.public_key(keys.raw(key, 65, "key"))
            seen = now["round"] if now and now["key"] == key else 0      # another key is another login
            login.write(trusts={"host": host, "key": key, "round": seen})
        elif now and now["host"] == host:
            login.write(closing=True, trusts=None)
        self.core.sessions.look_ended()
        self.core.notices.login_changed({"what": "changed", "round": login.data.get("round", 0)})

    def shut(self, device: str | None) -> bool:
        """"Not me" at a PC that takes passes (25.5): the password is another PC's, so what can be shut here is the
        trust and every entry that a pass came to. `device`: the one in question; a browser of this PC's own password
        shuts that password alone. True when there was a trust to end."""
        own = (self.core.devices.all.get(device) or {}).get("login")
        if not self.core.login.data.get("trusts") or (own and "until" not in own):
            return False
        try:
            self.core.login.write(closing=True, trusts=None)
        finally:
            self.core.sessions.look_ended()
            for one, entry in list(self.core.devices.all.items()):
                if "until" in (entry.get("login") or {}):
                    asyncio.get_running_loop().call_soon(self.core.devices.let_go, one, "Not me")
            self.core.audit.write("signout", {"why": "Not me"}, device)
        return True

    def holds(self, given: dict) -> bool:
        """Whether a login that came with a pass still counts."""
        trusts = self.core.login.data.get("trusts")
        return bool(trusts) and given.get("round", 0) >= trusts["round"]

    def take(self, text: str, pub: bytes, origin: str) -> dict:
        """Whom the pass lets look: {name, os, own, until, round}; `until` in Clock.now(). pass_refused otherwise."""
        trusts = self.core.login.data.get("trusts")
        listed = pcs.by_host(trusts["host"]) if trusts else None
        name = listed.name if listed else trusts["host"] if trusts else "another PC"

        def refused(why: str, said: str) -> VpcError:
            return VpcError("pass_refused", said, {"why": why})
        untrusted = refused("untrusted", f"{self.config.pc} takes no login of {name} any more.")
        if not trusts:
            raise untrusted
        if not self.clock.synced():
            raise refused("clock", f"The clock of {self.config.pc} is wrong.")
        try:
            said, sig = (unb64u(part) for part in text.split("."))
            if len(sig) != 64 or not keys.signed(keys.raw(trusts["key"]), b64u(sig), lp("vpc1 pass", said)):
                raise untrusted
            found = keys.strict_json(said)
            fits = found["v"] == 1 and found["host"] == self.config.host and found["pub"] == b64u(pub) \
                and origin == f"https://{trusts['host']}" and type(found["iat"]) is int and type(found["round"]) is int
        except (ValueError, KeyError, TypeError):
            raise untrusted from None
        if not fits:
            raise untrusted
        now = self.clock.signed()
        if found["iat"] > now + AHEAD:
            raise refused("differ", "The clocks of the two PCs differ.")
        if now - found["iat"] > LIFE or found["round"] < trusts["round"]:
            raise refused("old", "That pass has run out. Sign in again.")
        if found["round"] > trusts["round"]:
            self.core.login.write(trusts={**trusts, "round": found["round"]})
        return {"name": str(found.get("name"))[:60], "os": found.get("os") if found.get("os") in SYSTEMS else "other",
                "own": found.get("own") is True, "round": found["round"],
                "until": self.clock.now() + found["iat"] + LIFE - now}

    def keep(self, entry: dict, taken: dict, made: bool = False) -> None:
        """The pass in the entry of its browser. made: the entry is there by the pass alone, and stays bound to it."""
        old = entry.get("login") or {}
        now = self.clock.now()
        self.core.devices.change(entry["id"], login={
            "at": old.get("at", now), "used": now, "round": taken["round"], "until": taken["until"],
            **({"only": True} if made or old.get("only") else {})})

    def renew(self, sid: str, text: str) -> int:
        """A newer pass on a socket that runs: the new look_until."""
        session = self.core.sessions.get(sid)
        entry = self.core.devices.get(session.device)
        self.keep(entry, self.take(text, keys.raw(entry["pub"]), session.origin))
        session.looks = True
        return self.core.login.look_until(self.core.devices.get(session.device))

    # what he removed here gets no entry by a pass, until it comes in by code or number

    def _gone(self) -> dict:
        now = self.clock.now()
        return {d: when for d, when in self.core.login.data.get("removed", {}).items() if now - when < GONE_FOR}

    def removed(self, device: str) -> None:
        found = {**self._gone(), device: self.clock.now()}
        self.core.login.write(closing=True, removed=dict(sorted(found.items(), key=lambda item: item[1])[-KEPT:]))

    def forget(self, device: str) -> None:
        if device in (found := self._gone()):
            del found[device]
            self.core.login.write(removed=found)

    def was_removed(self, device: str) -> bool:
        return device in self._gone()
