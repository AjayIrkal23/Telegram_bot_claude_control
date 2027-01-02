"""The list of his PCs, which vpc-root owns (contracts 27.1, 27.8): peers.json, the three files of /etc/vpc that
agent and door read, the keys of the peer link, and what goes with an entry that is taken off."""
import asyncio
import hashlib
import json

from cryptography.hazmat.primitives import hashes
from cryptography.hazmat.primitives.kdf.hkdf import HKDF

from vpc.common import page
from vpc.common.protocol import VpcError, b64u, lp

from .. import store
from . import keys, peercard, peerfiles, peername
from .peerfiles import page_rule

LEAVE_WAIT = 5.5        # the agent has 5 s to say "gone" to every peer before the lists are emptied
HOUR = 3600
SLOW = ("heard", "build")       # written at most once an hour


class Peers:
    def __init__(self, core):
        self.core, self.config, self.clock = core, core.config, core.clock
        self.path = core.store.path("peers")
        try:
            found = store.read(self.path) or {}
        except store.Broken:
            core.store.set_aside(self.path)
            core.store.broken.append("peers")
            found = {}
        self.all: dict[str, dict] = {host: entry for host, entry in found.items() if isinstance(entry, dict)}

    def save(self, entries: dict) -> None:
        store.write(self.path, json.dumps(entries, separators=(",", ":")).encode())
        self.all = entries

    def _need(self, host: str) -> dict:
        if host not in self.all:
            raise VpcError("not_found", "That PC is not on the list.")
        return self.all[host]

    # what others ask

    def _theirs(self) -> list[str]:
        """The hosts whose page this PC accepts, in the order in which they joined. Never that of a shared PC when
        this one is his alone, whatever the entry says."""
        found = [(entry["since"], host) for host, entry in self.all.items()
                 if entry["page"] == "theirs" and (self.config.shared or not entry["shared"])]
        return [host for _, host in sorted(found)]

    def origins(self) -> list[str]:
        return [f"https://{host}" for host in (*self._theirs(), self.config.host)]

    def listing(self) -> str:
        return next(iter(self._theirs()), self.config.host)

    def bot_ids(self) -> set[int]:
        rows = [*self.all.values(), *(other for entry in self.all.values() for other in entry.get("others", ()))]
        return {row["bot_id"] for row in rows if isinstance(row.get("bot_id"), int)}

    def alone_with_mine(self) -> str | None:
        return next((entry["name"] for entry in self.all.values() if not entry["shared"]), None)

    def others(self) -> list[dict]:
        """PCs that this one knows only through the listing PC."""
        known = {self.config.host, *self.all}
        return [other for host in self._theirs() for other in self.all[host].get("others", ())
                if other["host"] not in known]

    def key(self, host: str, client_nonce: str, server_nonce: str, client: bool) -> dict:
        """The two keys of one peer link: ECDH of the two root keys that are pinned, and both nonces (27.4)."""
        entry = self._need(host)
        theirs = keys.raw(entry["root_pub"], 65, "root_pub")
        nonces = keys.raw(client_nonce, 32, "client_nonce") + keys.raw(server_nonce, 32, "server_nonce")
        ends = (self.config.host, host) if client else (host, self.config.host)
        derived = HKDF(algorithm=hashes.SHA256(), length=64, salt=hashlib.sha256(nonces).digest(),
                       info=lp("vpc1 peer", *ends)).derive(self.core.key.exchange(theirs))
        first, second = b64u(derived[:32]), b64u(derived[32:])
        return {"out": first, "in": second} if client else {"out": second, "in": first}

    # what changes the list

    def add(self, card: dict, mine: str, inviter: bool = False, claims_alone: str | None = None) -> None:
        """A PC that joined, or joined anew. card: {host, name, system, shared, root_pub, bot_id?, wake?};
        mine: "mine", "theirs" or "none"; inviter: this PC gave the invitation."""
        old = self.all.get(card["host"], {})
        self.save({**self.all, card["host"]: {
            "name": card["name"], "system": card["system"], "shared": card["shared"],
            **page.look(card["name"], card["shared"]), "place": old.get("place", ""),
            **({"wake": card["wake"]} if card.get("wake") else {}), "root_pub": card["root_pub"],
            **({"bot_id": card["bot_id"]} if card.get("bot_id") else {}), "page": mine, "inviter": inviter,
            "since": old.get("since", self.clock.wall()), "away": False, "claims_alone": claims_alone,
            "heard": int(self.clock.wall()), "build": old.get("build", ""), "others": old.get("others", [])}})
        self.write()

    def _login_over(self) -> None:
        """A shared PC that now belongs with one of his alone ends its web login, for good (29, line 25.1)."""
        login = self.core.login
        if login.data.get("hash") and (name := login.belongs_to()):
            self.core.sessions.look_ended()
            self.core.notices.login_ended(name)
            login.write(closing=True, salt="", hash="", round=login.data.get("round", 0) + 1)

    def card(self, host: str, card: dict) -> None:
        """What the other PC says of itself, at each connection (27.4)."""
        entry, now = self._need(host), int(self.clock.wall())
        told = peercard.read(card, host)
        new = {**entry, "system": told["system"], "away": False, "build": told["build"], "heard": now}
        new["name"], refused = peername.after(self, host, told["name"])     # refused: the name stays, all else counts
        for key in ("wake", "bot_id"):
            if told[key]:
                new[key] = told[key]
        before = dict(self.core.invites.held()).get(host, entry)        # while it joins again, what comes back if it does not
        stricter = told["shared"] and not (entry["shared"] and before["shared"])
        if stricter:
            new["shared"] = True
        if told["shared"]:
            new["claims_alone"] = None
        elif entry["shared"] and entry.get("claims_alone") != "refused":
            new["claims_alone"] = "asked"      # the word of a shared PC does not open one that is his alone
        new.update(page.look(new["name"], new["shared"]))
        if new["page"] == "theirs":
            new["others"] = told["others"]
        changed = any(new[key] != entry.get(key) for key in new if key not in SLOW)
        if stricter and not self.config.shared:
            self._end_access(host, new["name"])         # before the entry says so: what breaks off is done again
            self.core.invites.keep_shared(host)
        if changed or now - entry.get("heard", 0) >= HOUR:
            self.save({**self.all, host: new})
        if changed:
            self.write()
        if refused:
            raise refused

    def alone(self, host: str, yes: bool) -> None:
        entry = self._need(host)
        if entry.get("claims_alone") != "asked":
            raise VpcError("refused", "That PC has not said that only you use it now.")
        answer = {"shared": False, "claims_alone": None} if yes else {"claims_alone": "refused"}
        new = {**entry, **answer}
        new.update(page.look(new["name"], new["shared"]))
        if yes:
            new["page"] = page_rule(self.config.shared, False, new.get("inviter", False))
        self.save({**self.all, host: new})
        self.write()

    def renamed(self, host: str, name: str) -> None:
        entry = self._need(host)
        taken = {self.config.pc, *(other["name"] for where, other in self.all.items() if where != host)}
        if not peercard.good_name(name) or name in taken:
            raise VpcError("refused", f"Another of your PCs is called {name}." if name in taken else "No such name.")
        self.save({**self.all, host: {**entry, "name": name, **page.look(name, entry["shared"])}})
        self.write()

    def _end_access(self, host: str, name: str) -> None:
        """Its trusts and shows, then every device that came in from its page."""
        login = self.core.login
        if (login.data.get("trusts") or {}).get("host") == host:
            self.core.passes.trust(host, "", False)
        if host in login.data.get("shows", {}):
            self.core.passes.show(host, None)
        origin = f"https://{host}"
        for device in [d for d, entry in self.core.devices.all.items() if entry.get("origin") == origin]:
            self.core.devices.let_go(device, f"the page of {name}")

    def restore(self, host: str, entry: dict) -> None:
        self.save({**self.all, host: entry})

    def drop(self, host: str, why: str) -> str:
        """What goes with an entry, in the order of 27.8. The peer link is the agent's, the files are `write`'s."""
        name = self.all[host]["name"]
        self._end_access(host, name)
        self.save({where: entry for where, entry in self.all.items() if where != host})
        self.core.audit.write("pc_leave", {"name": name, "host": host, "why": why})
        return name

    def moved(self, old: str, new: str, at: int) -> None:
        """The same PC at another address (27.8): the devices of the old one go, the rest of its entry stays.
        at: when it said so; an older word of a move counts no more."""
        name = self.all[old]["name"]
        self._end_access(old, name)
        self.save({new if host == old else host: entry | {"moved_at": at} if host == old else entry
                   for host, entry in self.all.items()})
        self.core.audit.write("pc_join", {"name": name, "host": new})
        self.write()

    def forget(self, name: str, why: str) -> None:
        """`name`: a name or a host. One that is no peer stands only on the list of the bot."""
        host = name if name in self.all else next((h for h, e in self.all.items() if e["name"] == name), None)
        if host is None:
            self.core.emit({"event": "forget", "name": name, "host": name})
            return
        called = self.all[host]["name"]
        self.core.emit({"event": "forget", "name": called, "host": host})      # first: the link says goodbye with it
        self.drop(host, why)
        self.write()

    def gone(self, host: str, keep: bool) -> None:
        """The other PC says goodbye. keep: it was uninstalled and comes back; everything else stays as it is."""
        if host not in self.all:
            return
        if keep:
            self.save({**self.all, host: {**self.all[host], "away": True}})
            self.core.audit.write("pc_leave", {"name": self.all[host]["name"], "host": host, "why": "not installed"})
        else:
            # No event "forget": the sender takes its own line off the bot's list, and may still be on it.
            self.core.notices.pc_left(self.drop(host, "removed at that PC"))
        self.write()

    async def leave(self, purge: bool) -> bool:
        """This PC is removed. The agent says "gone" to every peer; with purge the lists are emptied then."""
        self.core.emit({"event": "leave", "purge": purge})
        if self.all:
            await asyncio.sleep(LEAVE_WAIT)
        if purge and self.all:
            for host in list(self.all):
                self.drop(host, "this PC was removed")
            self.write()
        return True

    def write(self, bot: str = "") -> None:
        """The three files of /etc/vpc anew. Every change of the list or of this PC's sharing comes through here."""
        self._login_over()
        peerfiles.write(self, bot)


def _peer_card(core, host: str, card: dict) -> bool:
    core.peers.card(host, card)
    return True


def _peer_gone(core, host: str, keep: bool) -> bool:
    core.peers.gone(host, keep)
    return True


def _forget(core, name: str) -> bool:
    core.peers.forget(name, "taken off")
    return True


OPS = {
    "peer_key": (lambda core, **given: core.peers.key(**given),
                 {"host": "str(200)", "client_nonce": "str(64)", "server_nonce": "str(64)", "client": "bool"}),
    "peer_card": (_peer_card, {"host": "str(200)", "card": "obj"}),
    "peer_gone": (_peer_gone, {"host": "str(200)", "keep": "bool"}),
}
ADMIN = {"forget": (_forget, {"name": "str(100)"})}
ROOT = {"leave": (lambda core, purge: core.peers.leave(purge), {"purge": "bool"})}
