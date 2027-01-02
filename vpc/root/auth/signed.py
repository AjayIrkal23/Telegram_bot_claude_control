"""Signed actions (contracts 6.2 and 7): the device key signs every one, so the agent can neither make nor change nor
repeat one. The checks stand in the order in which they are safe: signature, session, number, level, proof."""
import hashlib

from vpc.common import registry
from vpc.common.protocol import VpcError, lp

from ..ops import fields
from . import keys
from .sessions import Session

# These only take access away, or set the first PIN: also from a browser that is locked
WITHOUT_UNLOCK = {"auth.lock", "auth.signout", "auth.pin.set", "vpc.lock_all", "vpc.chat.close"}
# What lets somebody in, or can do anything afterwards, asks every time, also within danger_minutes
OWN_PROOF = {"auth.pin.change", "vpc.pair.code", "vpc.web.approve", "term.root.new", "vpc.chat.files", "vpc.login.set",
             "vpc.login.trust", "vpc.login.control", "vpc.pc.invite", "vpc.pc.alone", "vpc.bot.set"}
# A browser that is only for today lets nobody in and changes no door
NOT_FOR_TODAY = {"vpc.pair.code", "vpc.web.approve", "vpc.bot.set", "auth.pin.set", "auth.pin.change"}
NOT_FOR_TODAY_AREAS = ("vpc.login.", "vpc.pc.")
TODAY = "This browser is only signed in for today. Use your phone for that."
PHONE = "This browser may only look. Confirm it on your phone first."
# Their answer is secret: there has to be a seal that it can go back in
SECRET_ANSWER = {"vpc.pair.code", "net.wifi.share", "vpc.pc.invite"}
# Signed like an action, though the registry has none of that name (6.2)
PASSKEY = {"cred_id": "str(1400)", "spki": "str(2800)", "alg": "int", "client_data": "str(8192)",
           "auth_data": "str(8192)"}
_BODY = {"sid", "seq", "epoch", "act", "args", "seal"}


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
            if not entry and request.get("act") == "passkey_register" and isinstance(request.get("args"), dict):
                what = "passkey_register"       # the log names it; its keys say nothing there
                self._may(session, what, "U", request.get("epoch"))
                done = await self.core.unlocking.passkey_register(sid, request.get("seal"),
                                                                  **fields(request["args"], PASSKEY))
                self._log(session, "act", what, None)
                return {"result": done}
            if not entry:
                raise VpcError("unknown_action", "This PC does not know that action.")
            try:
                clean = registry.validate(what, args)
            except ValueError as error:
                raise VpcError("bad_args", str(error)) from None
            answer = await self._run(session, entry, clean, request.get("seal"), request.get("epoch"), opened_at)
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

    async def _run(self, session: Session, entry: dict, args: dict, seal: object, epoch: object,
                   opened_at: float) -> dict:
        core, act = self.core, entry["id"]
        level = registry.level_for(act, core.config.shared)
        if entry["by"] != "R" and level != "D":
            raise VpcError("bad_args", "That action goes to the agent.")
        self._may(session, act, level, epoch)
        if core.config.switches["updates"] == "list_only" and (
                args.get("on") if act == "sys.auto_updates" else act.startswith("pkg.") and act != "pkg.apt.refresh"):
            raise VpcError("refused", f"Packages of {core.config.pc} are only listed here, not changed.")
        disturbs = act.startswith("pkg.") or (act.startswith("power.") and act != "power.cancel")
        if disturbs and core.config.setup_runs():       # 27.6; asked before his PIN is
            raise VpcError("busy", f"A setup of {core.config.pc} is running. Try again when it has ended.")
        opened = None if seal is None else core.unlocking.open(session, seal)
        if act in SECRET_ANSWER and not opened:
            raise VpcError("bad_args", "The answer is secret and needs a seal.")
        proof = await self._danger(session, act, opened) if level == "D" else None
        # the rest a page asks by itself, with nobody there; so does a queue for the address of its next file
        if level != "L" and entry["log"] and act != "rfiles.upload":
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

    def _may(self, session: Session, act: str, level: str, epoch: object) -> None:
        device = self.core.devices.get(session.device)
        if not self.core.devices.controls(device) and act not in registry.LOOK_ONLY:
            raise VpcError("need_phone", PHONE)
        if device["temp"] and (act in NOT_FOR_TODAY or act.startswith(NOT_FOR_TODAY_AREAS)):
            raise VpcError("refused", TODAY)
        if act in WITHOUT_UNLOCK or (level == "L" and session.door == "tg"):
            return
        if not self.core.pins.is_set:
            raise VpcError("need_pin_setup", f"{self.core.config.pc} has no PIN yet.")
        self.core.sessions.need(session.device)
        if epoch != session.epoch:      # signed before the last lock or unlock, and held back since
            raise VpcError("locked", "This was signed before the last lock.")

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
