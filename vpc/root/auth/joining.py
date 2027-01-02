"""The new PC's side of joining (contracts 27.3, 27.5): taking an invitation, asking the inviting PC, and undoing
what was written when it says no or the time is over. Also what both sides sign with."""
import hashlib
import hmac
import json
import time

from cryptography.hazmat.primitives import hashes
from cryptography.hazmat.primitives.kdf.hkdf import HKDF

from vpc.common import page
from vpc.common.protocol import INVITE_FAR, VpcError, b64u, lp, unb64u

from .. import store
from . import invitation, keys, peername
from .peers import page_rule

RENAME = ": sudo vpc setup --change name. Then join with a new invitation: sudo vpc setup --change join."


def key_of(code: bytes) -> bytes:
    """`k`: what is kept of the code, and what both messages are signed with."""
    return hashlib.sha256(lp("vpc1 invite key", code)).digest()


def id_of(k: bytes) -> str:
    return hashlib.sha256(lp("vpc1 invite id", k)).hexdigest()[:8]


def mac(key: bytes, *parts) -> str:
    return b64u(hmac.new(key, lp(*parts), hashlib.sha256).digest())


def same(given, expected: str) -> bool:
    return isinstance(given, str) and hmac.compare_digest(given.encode(), expected.encode())


class Joining:
    def __init__(self, core):
        self.core, self.config, self.clock = core, core.config, core.clock
        self.path = core.store.path("joining")

    def _state(self, **values) -> None:
        with self.core.store.edit("state") as new:
            new.update(values)

    def _own_card(self) -> dict:
        config = self.config
        return {"name": config.pc, "host": config.host, "system": "linux", "shared": config.shared,
                "root_pub": b64u(self.core.key.public), "bot_id": next(iter(config.bot_ids), None)}

    def _moved_key(self, root_pub: str) -> bytes:
        return HKDF(algorithm=hashes.SHA256(), length=32, salt=None,
                    info=b"vpc1 moved").derive(self.core.key.exchange(keys.raw(root_pub, 65, "root_pub")))

    def _unfit(self, sender: dict, host: str) -> str | None:
        """Why this PC cannot join the one that made the invitation. The other side judges this one (`Invites._clash`)."""
        peers, name = self.core.peers, sender["name"]
        if host == self.config.host:
            return "This PC cannot join itself."
        if peername.taken(peers, name, host):
            return peername.called(name, "this PC" if name == self.config.pc else "one of the two")
        if peers.all.get(host, sender)["root_pub"] != sender["root_pub"]:
            return f"{host} is known with another key."
        return None

    def start(self, line: str, others_use_it: bool) -> None:
        """`sudo vpc setup` brings the invitation. What it may open this PC decides, never the line (27.3)."""
        core, config, data = self.core, self.config, invitation.read(line)
        sender, host = data["from"], data["from"]["host"]
        if data["until"] > self.clock.wall() + INVITE_FAR:
            raise VpcError("bad_args", invitation.WRONG)
        if data["until"] < self.clock.wall():
            ended = time.strftime("%H:%M", time.localtime(data["until"]))
            raise VpcError("refused", f"This invitation ended at {ended}. Make a new one.")
        if why := self._unfit(sender, host):
            if not self._current():             # what goes on already keeps its line
                self._state(joining={"name": sender["name"], "until": data["until"], "error": why})
            raise VpcError("refused", why)
        self._undo("")                          # an earlier joining that still goes on
        alone = not config.shared
        shared = sender["shared"] or (alone and others_use_it)
        closed = alone and shared               # the page, the device and the login of the line do not count
        device = data.get("device") if not closed else None
        if device and device["origin"] != f"https://{host}":
            device = None
        number = keys.device_id(unb64u(device["pub"])) if device else None
        login = data.get("login") if not closed and not sender["shared"] else None
        login = login if login and login["host"] == host else None
        refuses = alone and others_use_it and not sender["shared"]
        mine = "none" if refuses else page_rule(config.shared, shared, False)
        claims = "refused" if refuses else None
        before = core.peers.all.get(host)
        if before and alone and others_use_it:  # his answer stays, also when this joining does not happen
            before = {**before, "shared": True, **page.look(before["name"], True), "page": mine, "claims_alone": claims}
        joining = {"k": b64u(key_of(data["code"])), "until": data["until"], "from": sender,
                   "login": bool(login), "trusts": core.login.data.get("trusts") if login else None,
                   "device": number if number not in core.devices.all else None,
                   "entry": before, "hosts": list(core.peers.all)}
        store.write(self.path, json.dumps(joining).encode())
        if closed:                              # what let its people in ends now, whatever becomes of the joining
            core.peers._end_access(host, sender["name"])
        core.peers.add({**sender, "system": "linux", "shared": shared}, mine, claims_alone=claims)
        if device:
            self._let_in(device, sender["name"])
        if login:
            core.passes.trust(host, login["key"], True)
        self._state(joining={"name": sender["name"], "until": data["until"]})
        core.emit({"event": "join", "host": host})

    def _let_in(self, device: dict, sender: str) -> None:
        entry = self.core.devices.enter(unb64u(device["pub"]), device["label"], device["platform"], device["door"],
                                        control=True, login=None, origin=device["origin"])
        self.core.notices.say(f"New device: {entry['label']} ({entry['platform']}) can now control {self.config.pc}. "
                              f"It came with the invitation from {sender}.", push=("access", "paired", "paired"))

    def _joining(self) -> dict | None:
        try:
            return store.read(self.path)
        except store.Broken:
            store.Store.set_aside(self.path)
            return None

    def _undo(self, why: str) -> None:
        """What `start` wrote goes again, and the reason stays until the next joining. What he took off the list or ended
        meanwhile stays so."""
        if not (joining := self._joining()):
            return
        core, sender, was = self.core, joining["from"], joining["trusts"]
        host = sender["host"]
        off = [one for one in (host, *joining.get("hosts", ())) if one not in core.peers.all]
        trusts = (core.login.data.get("trusts") or {}).get("host")
        if joining["device"]:
            core.devices.let_go(joining["device"], "the joining did not happen")
        if joining["entry"] and host not in off:
            core.peers.restore(host, peername.before(core.peers, host, joining["entry"]))
        elif host not in off:
            core.peers.drop(host, "not joined")
        if joining["login"]:
            core.passes.trust(host, "", False)
            if was and was["host"] not in off and trusts == (None if host in off else host):
                core.login.write(trusts=was)        # as it was: its round says which passes still count
        self.path.unlink(missing_ok=True)
        self._state(joining={"name": sender["name"], "until": joining["until"], "error": why} if why else {})
        core.peers.write()

    def _current(self) -> dict | None:
        """The joining that goes on; one whose time is over ends here."""
        joining = self._joining()
        if not joining:
            return None
        name, off = joining["from"]["name"], joining["from"]["host"] not in self.core.peers.all
        if off or joining["until"] < self.clock.wall():
            self._undo("" if off else f"The invitation from {name} ran out before {name} answered. Make a new one.")
            return None
        return joining

    def held(self) -> list[tuple[str, dict]]:
        """(host, entry) of before the joining that goes on, which comes back when it does not happen: its name is not free."""
        joining = self._joining() or {}
        host = joining["from"]["host"] if joining.get("entry") else None
        return [(host, joining["entry"])] if host in self.core.peers.all else []

    def keep_shared(self, host: str) -> None:
        """The PC at `host` has said that others use it. That counts at once (27.8) and stays, also when it is joining again and that
        does not happen."""
        if was := dict(self.held()).get(host):
            entry = {**was, "shared": True, **page.look(was["name"], True)}
            store.write(self.path, json.dumps({**self._joining(), "entry": entry}).encode())

    def _need_current(self) -> dict:
        if joining := self._current():
            return joining
        raise VpcError("not_found", "This PC is not joining another one.")

    def join_begin(self) -> dict:
        joining, config = self._need_current(), self.config
        k, sender = unb64u(joining["k"]), joining["from"]
        card = self._own_card()
        was = self.core.store.state["moved"].get(sender["host"]) or self.core.store.state["joined_host"]
        if was and was != config.host:          # this PC has another address now: proven with both root keys
            card["old"] = {"host": was, "mac": mac(self._moved_key(sender["root_pub"]), "vpc1 moved", was,
                                                   config.host)}
        text = json.dumps(card, separators=(",", ":"))
        return {"message": {"t": "join", "id": id_of(k), "card": text,
                            "mac": mac(k, "vpc1 join", sender["host"], text)}}

    def join_end(self, message: dict) -> dict:
        """The answer of the inviting PC. {"peer": {name, host}} when it is done, else {"peer": None}."""
        joining, host = self._need_current(), self.config.host
        k, sender = unb64u(joining["k"]), joining["from"]
        kind, given = message.get("t"), message.get("mac")
        name = sender["name"]
        if kind == "join_no":
            code, why = str(message.get("code"))[:40], str(message.get("msg"))[:300]
            if given is None:
                self._state(joining={"name": name, "until": joining["until"], "error":
                                     f"{name} does not know this invitation. When you have made a newer one, "
                                     "enter that."})
                return {"peer": None}
            if same(given, mac(k, "vpc1 join no", host, code, why)):
                if why.startswith("Another of your PCs is called "):    # in the words of this PC: they hold commands
                    why = peername.called(self.config.pc)
                    why = why[:1].lower() + why[1:-1] + RENAME
                else:       # words of another PC: one line, and only inside the marks (`words` in install/page/dom.js)
                    plain = "".join(c if "!" <= c <= "~" else " " for c in why.replace('"', "'"))
                    why = f'"{" ".join(plain.split())}"'
                self._undo(f"{name} said no: {why}")
                return {"peer": None}
        text = message.get("card")
        if kind != "join_ok" or not isinstance(text, str) or not same(given, mac(k, "vpc1 join ok", host, text)):
            raise VpcError("bad_args", f"That is no answer of {name}.")
        try:
            card = keys.strict_json(text)
        except (ValueError, RecursionError):
            card = {}
        if card.get("root_pub") != sender["root_pub"]:
            raise VpcError("bad_args", f"That is no answer of {name}.")
        try:
            self.core.peers.card(sender["host"], card)
        except VpcError as error:
            if error.code == "bad_args":        # no card. Else only its newer name is refused: joined under that of the line
                raise
        self.path.unlink(missing_ok=True)
        self._state(joining={}, joined_host=host)
        return {"peer": {"name": name, "host": sender["host"]}}
