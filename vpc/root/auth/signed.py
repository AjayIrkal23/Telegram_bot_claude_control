"""Signed actions (contracts 6.2 and 7): the device key signs every one, so the agent can neither make nor change nor
repeat one. The checks stand in the order in which they are safe: signature, session, number, level, proof."""
import hashlib

from vpc.common import registry
from vpc.common.protocol import VpcError, lp

from . import keys
from .sessions import Session

# These only take access away, or set the first PIN: also from a browser that is locked
WITHOUT_UNLOCK = {"auth.lock", "auth.pin.set", "vpc.lock_all", "vpc.chat.close"}
# What lets somebody in, or can do anything afterwards, asks every time, also within danger_minutes
OWN_PROOF = {"auth.pin.change", "vpc.pair.code", "vpc.web.approve", "term.root.new"}
# Their answer is secret: there has to be a seal that it can go back in
SECRET_ANSWER = {"vpc.pair.code", "net.wifi.share"}
_BODY = {"sid", "seq", "act", "args", "seal"}


class Signed:
    def __init__(self, core):
        self.core = core

    async def act(self, sid: str, body: str, sig: str, opened_at: float) -> dict:
        session = self.core.sessions.get(sid)
        what = "?"
        args: object = None
        try:
            request = self._read(session, body, sig)
            entry = registry.load().get(request.get("act")) if isinstance(request.get("act"), str) else None
            if entry:                           # signed by him: the log may name it, also when it is refused below
                what, args = entry["id"], request.get("args")
            self._count(session, request)
            if not entry:
                raise VpcError("unknown_action", "This PC does not know that action.")
            try:
                clean = registry.validate(what, args)
            except ValueError as error:
                raise VpcError("bad_args", str(error)) from None
            answer = await self._run(session, entry, clean, request.get("seal"), opened_at)
        except VpcError as error:
            self._log(session, "act_fail", what, args, error.code)
            raise
        except Exception as error:              # a verb broke: nothing of its text leaves, it may hold a secret
            self.core.broke(error)
            self._log(session, "act_fail", what, args, "failed")
            raise VpcError("failed", "That did not work.") from None
        self._log(session, "act", what, args)
        return answer

    def _read(self, session: Session, body: str, sig: str) -> dict:
        text = body.encode("utf-8", "surrogatepass")
        pub = keys.raw(self.core.devices.get(session.device)["pub"])
        message = lp("vpc1 act", self.core.config.host, hashlib.sha256(text).digest())
        if not keys.signed(pub, sig, message):
            raise VpcError("refused", "The signature is wrong.")
        try:
            return keys.strict_json(body)
        except ValueError:
            raise VpcError("bad_args", "The action cannot be read.") from None

    @staticmethod
    def _count(session: Session, request: dict) -> None:
        """For this session, and never a second time."""
        if set(request) - _BODY or request.get("sid") != session.sid:
            raise VpcError("refused", "That is for another connection.")
        seq = request.get("seq")
        if type(seq) is not int or not session.seq < seq < 2**53:
            raise VpcError("refused", "This was sent before.")
        session.seq = seq

    async def _run(self, session: Session, entry: dict, args: dict, seal: object, opened_at: float) -> dict:
        core, act = self.core, entry["id"]
        level = registry.level_for(act, core.config.shared)
        if entry["by"] != "R" and level != "D":
            raise VpcError("bad_args", "That action goes to the agent.")
        self._may(session, act, level)
        if core.config.switches["updates"] == "list_only" and (
                args.get("on") if act == "sys.auto_updates" else act.startswith("pkg.") and act != "pkg.apt.refresh"):
            raise VpcError("refused", f"Packages of {core.config.pc} are only listed here, not changed.")
        opened = None if seal is None else core.unlocking.open(session, seal)
        if act in SECRET_ANSWER and not opened:
            raise VpcError("bad_args", "The answer is secret and needs a seal.")
        proof = await self._danger(session, act, opened) if level == "D" else None
        if level != "L" and entry["log"]:       # the rest a page asks by itself, with nobody there
            core.sessions.use(session.device)
        if entry["by"] == "A":
            return {"allow": {"act": act, "args": args}}
        verb = core.areas.verbs.get(act)
        if not verb:
            raise VpcError("not_supported", f"{core.config.pc} cannot do that yet.")
        rctx = core.context(session, act, seal=opened, proof=proof, opened_at=opened_at)
        data = await verb(rctx, args, (opened.data.get("secret") if opened else None) or {})
        if isinstance(data, dict) and set(data) == {"change"}:
            return data
        if act.startswith("net.") and act not in SECRET_ANSWER and "uuid" in args:     # a connection, without Keep
            await core.changes.way.outdate({args["uuid"]})
        return {"result": data}

    def _may(self, session: Session, act: str, level: str) -> None:
        if act in WITHOUT_UNLOCK or (level == "L" and session.door == "tg"):
            return
        if not self.core.pins.is_set:
            raise VpcError("need_pin_setup", f"{self.core.config.pc} has no PIN yet.")
        self.core.sessions.need(session.device)

    async def _danger(self, session: Session, act: str, opened) -> str | None:
        """What proved a `D` action: pin, bio, passkey, or None for a proof that is still young enough."""
        if opened and {"pin", "bio", "passkey"} & set(opened.data):
            return await self.core.unlocking.prove(session, opened, only_pin=act == "auth.pin.change")
        minutes = self.core.config.switches["danger_minutes"]
        if act in OWN_PROOF or not self.core.sessions.proved_within(session.device, minutes):
            raise VpcError("need_pin", "The PIN is needed for this.")
        return None

    def _log(self, session: Session, ev: str, act: str, args: object, code: str | None = None) -> None:
        """Every `by: R` and every `D` action, allowed or refused, except those that the registry leaves out.
        need_pin is a question, not a refusal: the action comes again."""
        entry = registry.load().get(act)
        if code == "need_pin" or (entry and not entry["log"]):
            return
        detail = {"act": act, "args": args if isinstance(args, dict) else {}, **({"code": code} if code else {})}
        self.core.audit.write(ev, detail, session.device)
