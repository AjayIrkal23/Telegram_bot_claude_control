"""A PC that has another address now (contracts 27.5, 27.8). Its other PCs know it under the old one, so it calls each
of them as a joining PC does, with a card that carries `old`; both root keys prove it, and the entry moves."""
import json

from vpc.common.protocol import VpcError

from . import keys, peercard
from .joining import Joining, mac, same

_UNKNOWN = {"message": {"t": "join_no", "code": "not_found", "msg": "This PC does not know that move."}}
FRESH = 600             # seconds; a move is said anew at every call, so only two clocks far apart pass this


class Moving(Joining):
    def look_moved(self) -> None:
        """At each start and reload: whoever knew this PC under the address of the last run has to hear of the new one."""
        state, now = self.core.store.state, self.config.host
        if state["host"] == now:
            return
        moved = dict(state["moved"])
        if state["host"]:
            for host in self.core.peers.all:
                moved.setdefault(host, state["host"])      # one that has not heard of the last move knows the one before
        self._state(host=now, moved={host: old for host, old in moved.items() if old != now})

    def to_call(self) -> list[str]:
        """The PCs that the agent has to call now: those that have to hear of a move, and the one that invited us."""
        hosts = [host for host in self.core.store.state["moved"] if host in self.core.peers.all]
        if joining := self._current():
            hosts.append(joining["from"]["host"])
        return list(dict.fromkeys(hosts))

    def _told(self, host: str) -> None:
        moved = self.core.store.state["moved"]
        if host in moved:
            self._state(moved={other: old for other, old in moved.items() if other != host})

    def join_begin(self, host: str | None = None) -> dict:
        joining = self._current()
        if joining and host in (None, joining["from"]["host"]):
            return super().join_begin()
        was, entry = self.core.store.state["moved"].get(host), self.core.peers.all.get(host)
        if not was or not entry:
            raise VpcError("not_found", "This PC is not joining another one.")
        key = self._moved_key(entry["root_pub"])
        card = json.dumps({**self._own_card(), "at": int(self.clock.signed()),
                           "old": {"host": was, "mac": mac(key, "vpc1 moved", was, self.config.host)}},
                          separators=(",", ":"))
        return {"message": {"t": "join", "id": "moved", "card": card,
                            "mac": mac(key, "vpc1 moved card", host, card)}}

    def join_end(self, message: dict, host: str | None = None) -> dict:
        """host: who has answered. Without it, the answer is the inviting PC's."""
        joining = self._current()
        if host and not (joining and host == joining["from"]["host"]):
            return self._move_end(host, message)    # nothing of it concerns a joining that is under way too
        done = super().join_end(message)
        if done.get("peer"):
            self._told(done["peer"]["host"])
        return done

    def _move_end(self, host: str, message: dict) -> dict:
        was, entry = self.core.store.state["moved"].get(host), self.core.peers.all.get(host)
        if message.get("t") != "moved_ok" or not was or not entry:
            return {"peer": None}                   # it does not know the move yet: asked again
        key = self._moved_key(entry["root_pub"])
        if not same(message.get("mac"), mac(key, "vpc1 moved ok", self.config.host, was)):
            raise VpcError("bad_args", "That is no answer to a move.")
        self._told(host)
        return {"peer": {"name": entry["name"], "host": host}}

    def move_take(self, message: dict) -> dict:
        """At the PC that hears of it. Only the host of the entry changes: what else the card says comes with `card`."""
        text = message.get("card")
        try:
            card = keys.strict_json(text if isinstance(text, str) and len(text) <= 4096 else "")
            host, old, proof = card["host"], card["old"]["host"], card["old"]["mac"]
            peers = self.core.peers.all
            entry = peers.get(old) or peers.get(host)
            if not entry or entry["root_pub"] != card["root_pub"]:
                return _UNKNOWN
            key = self._moved_key(entry["root_pub"])
        except (ValueError, KeyError, TypeError, RecursionError):
            return _UNKNOWN
        if not (same(message.get("mac"), mac(key, "vpc1 moved card", self.config.host, text))
                and same(proof, mac(key, "vpc1 moved", old, host))):
            return _UNKNOWN
        if old in peers:
            taken = peers.get(host, entry)["root_pub"] != entry["root_pub"]
            if taken or host == self.config.host or not (peercard.good_host(host) and self._below(host)):
                return _UNKNOWN
            at = card.get("at")         # heard again later, when it is back at `old`, a move must not send it away
            if type(at) is not int or at <= entry.get("moved_at", 0) or abs(self.clock.signed() - at) > FRESH:
                return _UNKNOWN
            self.core.peers.moved(old, host, at)
        return {"message": {"t": "moved_ok", "mac": mac(key, "vpc1 moved ok", host, old)}}
