"""The invitation (contracts 27.3, 27.5): made and checked at the listing PC; the new PC's side is joining.py.
Whoever has the line within its time can put a PC into the list, so of the code only `k` is kept, every field of a
card is a stranger's text, and a line that is refused learns nothing."""
import json
import os
import re

from vpc.common.protocol import INVITE_LIFE, VpcError, b64u, unb64u

from . import keys, peercard, peername
from .joining import id_of, key_of, mac, same
from .moving import Moving
from .peers import page_rule

TRIES = 5
VOID = "This invitation is not valid any more. Make a new one."


def _no(code: str, text: str, k: bytes | None = None, host: str = "") -> dict:
    signed = {"mac": mac(k, "vpc1 join no", host, code, text)} if k else {}
    return {"message": {"t": "join_no", "code": code, "msg": text, **signed}}


class Invites(Moving):
    def _open(self) -> dict:
        invite = self.core.store.state["invite"]
        return invite if invite and invite["until"] >= self.clock.wall() else {}

    def _voided(self) -> list[dict]:
        """The codes that ended, the open one among them: their refusal can still be signed until their time is over,
        and the PC that used one still gets its answer."""
        state = self.core.store.state
        ended = [state["invite"]] if state["invite"] else []
        return [{key: one.get(key) for key in ("k", "until", "used")} for one in (*state["void"], *ended)
                if one["until"] >= self.clock.wall()]

    def drop(self) -> None:
        self._state(void=self._voided(), invite={})

    def pending(self) -> dict:
        tries = self._current() is not None             # first: a joining whose time is over ends here
        invite, joining = self._open(), self.core.store.state["joining"]
        waiting = invite and not invite["used"]
        return {"invite": {"until": invite["until"]} if waiting else None,
                "joining": {**joining, "tries": tries} if joining else None}

    def make(self, bot: bool, login: bool, device: str | None) -> dict:
        core, config, peers = self.core, self.config, self.core.peers
        if (listing := peers.listing()) != config.host:
            raise VpcError("refused", f"Make the invitation on the page of {peers.all[listing]['name']}: "
                                      "that one lists all your PCs.")
        code, until = os.urandom(16), int(self.clock.wall()) + INVITE_LIFE
        card = self._own_card()
        line = {"v": 1, **self._server(), "until": until, "code": b64u(code),
                "from": {key: card[key] for key in ("name", "host", "root_pub", "shared", "bot_id")},
                "names": [config.pc, *(entry["name"] for entry in peers.all.values()),
                          *(other["name"] for other in peers.others())]}
        if bot and config.token:
            line["bot"] = config.token
        entry = core.devices.all.get(device or "")
        if entry and entry.get("origin") == f"https://{config.host}":
            line["device"] = {key: entry[key] for key in ("pub", "label", "platform", "door", "origin")}
        login = bool(login and not config.shared and core.login.is_set and core.passes.key)
        if login:
            line["login"] = {"host": config.host, "key": core.passes.key}
        self._state(void=self._voided(), invite={"k": b64u(key_of(code)), "until": until, "login": login, "wrong": 0,
                                                 "used": None, "bot": "bot" in line})
        core.audit.write("invite", {"bot": "bot" in line, "login": login}, device)
        return {"line": "vpc1." + b64u(json.dumps(line, separators=(",", ":")).encode()), "until": until}

    def _server(self) -> dict:
        """The line of the server, from root.json; a PC without an address brings none."""
        try:
            server = json.loads(self.config.path.read_text("utf-8"))["server"]
            front = {key: str(server[key]) for key in ("addr", "cert_sha256")}
            return {"domain": str(server["domain"]), "front": front, "join": str(server["join"])}
        except (OSError, ValueError, KeyError, TypeError):
            return {}

    # what the new PC sends over the link

    def join(self, message: dict, addr: str) -> dict:
        """Returns {"message": join_ok | join_no}."""
        if message.get("id") == "moved":            # no invitation: a PC that is listed has another address
            return self.move_take(message)
        number, text, given = message.get("id"), message.get("card"), message.get("mac")
        if not (isinstance(text, str) and len(text) <= 4096 and isinstance(number, str)):
            return _no("not_found", "That is no request to join.")
        unknown = _no("not_found", "This PC does not know that invitation.")     # unsigned: anybody can send that
        invite = self._open()
        if not invite or number != id_of(unb64u(invite["k"])):
            for one in self.core.store.state["void"]:
                if one["until"] >= self.clock.wall() and number == id_of(unb64u(one["k"])):
                    return self._again(one, message) or self._refused(unb64u(one["k"]), text, "void", VOID)
            return unknown
        k = unb64u(invite["k"])
        if not same(given, mac(k, "vpc1 join", self.config.host, text)):
            self._state(invite={**invite, "wrong": invite["wrong"] + 1})
            if invite["wrong"] + 1 >= TRIES:
                self.drop()
            return unknown
        try:
            card = keys.strict_json(text)
            host = card.get("host")
            if not (peercard.good_host(host) and self._below(host)):
                raise ValueError
            read = peercard.read(card, host)
            keys.public_key(keys.raw(card.get("root_pub"), 65, "root_pub"))
        except (ValueError, TypeError, AttributeError, RecursionError, VpcError):
            return self._refused(k, text, "refused", "The card of that PC is not in order.")
        if invite["used"]:
            return self._again(invite, message) or self._refused(k, text, "void", VOID)
        if why := self._clash(card, read):
            return self._refused(k, text, "refused", why)
        self._take(card, read, invite)
        return self._welcome(k, host)

    def _below(self, host: str) -> bool:
        domain = self._server().get("domain")
        return not domain or bool(re.fullmatch(rf"pc(-[a-z0-9]{{1,32}})?\.{re.escape(domain)}", host))

    def _welcome(self, k: bytes, host: str) -> dict:
        answer = json.dumps(self._own_card(), separators=(",", ":"))
        return {"message": {"t": "join_ok", "card": answer, "mac": mac(k, "vpc1 join ok", host, answer)}}

    def _refused(self, k: bytes, text: str, code: str, why: str) -> dict:
        try:
            host = str(keys.strict_json(text)["host"])[:200]
        except (ValueError, KeyError, TypeError, RecursionError):
            host = ""
        return _no(code, why, k, host)

    def _again(self, one: dict, message: dict) -> dict | None:
        """The PC that used a code gets the same answer until the code's time is over, unless it was taken off."""
        k, text = unb64u(one["k"]), message["card"]
        if not one.get("used") or not same(message.get("mac"), mac(k, "vpc1 join", self.config.host, text)):
            return None
        try:
            card = keys.strict_json(text)
            sender = {"host": card["host"], "root_pub": card["root_pub"]}
        except (ValueError, KeyError, TypeError, RecursionError):
            return None
        entry = self.core.peers.all.get(one["used"]["host"])
        if sender != one["used"] or not entry or entry["root_pub"] != sender["root_pub"]:
            return None
        return self._welcome(k, sender["host"])

    def _moved_from(self, card: dict) -> str | None:
        """The host of the entry of this PC under another address, when its card proves the move."""
        old = card.get("old")
        if not isinstance(old, dict) or not isinstance(old.get("host"), str):
            return None
        entry = self.core.peers.all.get(old["host"])
        if entry and entry["root_pub"] == card["root_pub"] and same(
                old.get("mac"), mac(self._moved_key(card["root_pub"]), "vpc1 moved", old["host"], card["host"])):
            return old["host"]
        return None

    def _clash(self, card: dict, read: dict) -> str | None:
        host, root_pub, name = card["host"], card["root_pub"], read["name"]
        if host == self.config.host or root_pub == b64u(self.core.key.public):
            return "That is this PC itself."
        peers, moved = self.core.peers.all, self._moved_from(card)
        if host in peers and peers[host]["root_pub"] != root_pub:
            return f"{host} is known with another key."
        if any(e["root_pub"] == root_pub and h not in (host, moved) for h, e in peers.items()):
            return f"{name} was known at another address. Take the old entry off the list first."
        if peername.taken(self.core.peers, name, host, moved):
            return peername.called(name)
        return None

    def _take(self, card: dict, read: dict, invite: dict) -> None:
        core, host = self.core, card["host"]
        if moved := self._moved_from(card):
            core.peers.drop(moved, "moved to another address")
        core.peers.add({**read, "host": host, "root_pub": card["root_pub"]},
                       page_rule(self.config.shared, read["shared"], True), inviter=True)
        if invite["login"] and not self.config.shared:
            core.passes.show(host, card["root_pub"])
        self._state(invite={**invite, "used": {"host": host, "root_pub": card["root_pub"]}})
        core.notices.pc_joined(read["name"], host)
        core.audit.write("pc_join", {"name": read["name"], "host": host})


def _state_of(core) -> dict:
    """For topic `pcs`: the agent cannot read peers.json."""
    fields = ("since", "heard", "claims_alone", "others", "build")
    lost = core.store.state["lost"].get("name")
    return {**core.invites.pending(), **({"lost": lost} if lost else {}),
            "peers": {host: {key: entry.get(key) for key in fields} for host, entry in core.peers.all.items()}}


OPS = {
    "peer_join_begin": (lambda core, host=None: core.invites.join_begin(host), {"host": "str(200)?"}),
    "peer_join": (lambda core, message, addr: core.invites.join(message, addr), {"message": "obj", "addr": "str(64)"}),
    "peer_join_end": (lambda core, message, host=None: core.invites.join_end(message, host),
                      {"message": "obj", "host": "str(200)?"}),
    "peer_state": (_state_of, {}),
}
ADMIN: dict = {}
ROOT = {"join": (lambda core, line, others_use_it: core.invites.start(line, others_use_it) or True,
                 {"line": "str(16384)", "others_use_it": "bool"})}
