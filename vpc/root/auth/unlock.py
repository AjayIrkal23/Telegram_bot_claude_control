"""Unlocking (contracts 7): PIN, fingerprint or passkey out of a seal, for `unlock`, `bio_enroll` and `D` actions."""
import os
import time

from vpc.common.protocol import VpcError, b64u

from . import passkey
from .keys import Seal
from .sessions import Session
from .signed import PHONE, TODAY

CHALLENGE_LIFE, PIN_AFTER_PASSKEY, PASSKEYS_MAX = 120, 300, 30


class Unlocking:
    def __init__(self, core):
        self.core, self.config, self.clock = core, core.config, core.clock

    def open(self, session: Session, seal: object) -> Seal:
        """The opened seal. Its number has to rise, so that a recorded one opens nothing a second time."""
        opened = self.core.key.open(seal, session.raw)
        session.next_seal(opened.data["n"])
        return opened

    # unlock

    async def unlock(self, sid: str, seal: dict) -> dict:
        session = self.core.sessions.get(sid)
        try:
            return await self._unlock(session, self.open(session, seal))
        except VpcError as error:
            if error.code != "wrong_pin":       # that one has its line already, with the count
                self.core.audit.write("unlock_fail", {"code": error.code}, session.device)
            raise

    async def _unlock(self, session: Session, seal: Seal) -> dict:
        device, sessions = session.device, self.core.sessions
        kind, entry = self._kind(seal), self.core.devices.get(device)
        self._pass_counts(device)
        self.core.pins.ready(device)
        mark = sessions.mark(device)
        answer: dict = {}
        if not self.core.devices.controls(entry):       # it signed in and was never confirmed (25.4)
            # once its look is over the password comes first (25.2): the PIN alone would outlast the login's time limit
            if kind != "pin" or self.core.login.first_for(entry) != "pin" or self.core.login.look_end(entry) is None:
                raise VpcError("need_phone", PHONE)
            await self.core.pins.check_new(device, seal.data["pin"])
            self.core.devices.change(device, control=True, pin_at=self.clock.now())
        elif kind == "passkey":
            self._show_passkey(session, seal)
            if self._pin_is_due(device):
                session.passkey_at = self.clock.now()
                return {"unlocked_until": None, "need": "pin"}
        elif kind == "bio":
            token = self._show_token(session, seal, renew=True)
            answer = {"reply": seal.reply({"bio": token})}
        elif self.core.devices.has_passkey(device):
            shown = session.passkey_at
            if shown is None or self.clock.now() - shown > PIN_AFTER_PASSKEY:
                raise self._passkey_first(device, "This browser unlocks with its passkey first.")
            await self.core.pins.check(device, seal.data["pin"])
            session.passkey_at, kind = None, "passkey"      # one passkey, one right PIN: a mistyped one spends nothing
            self.core.devices.change(device, pin_at=self.clock.now())
        else:
            await self.core.pins.check(device, seal.data["pin"])
            self.core.devices.change(device, pin_at=self.clock.now())
        sessions.get(session.sid)               # it may have been removed, or locked, meanwhile
        sessions.still(device, mark)
        self._pass_counts(device)               # it may have ended, or been taken back, while the PIN was checked
        sessions.unlock(device, kind)
        self.core.audit.write("unlock", {"by": kind}, device)
        return {"unlocked_until": sessions.until_wall(device), "epoch": session.new_epoch(), **answer}

    @staticmethod
    def _kind(seal: Seal) -> str:
        kind = next((k for k in ("pin", "bio", "passkey") if k in seal.data), None)
        if not kind:
            raise VpcError("need_pin", "The PIN is needed.")
        return kind

    def _pass_counts(self, device: str) -> None:
        """A browser that came by a pass unlocks only while its pass counts (25.3), as pairing._known lets it connect."""
        entry = self.core.devices.get(device)
        if (entry.get("login") or {}).get("only") and self.core.login.look_end(entry) is None:
            raise VpcError("pass_refused", "Sign in again at the other PC.", {"why": "old"})

    def _pin_is_due(self, device: str) -> bool:
        """A computer's first unlock of each day, a phone's every 30 days, in whole days of the calendar."""
        entry = self.core.devices.get(device)
        days = self.config.switches["pin_days_phone" if entry["phone"] else "pin_days_computer"]

        def day(moment: float) -> int:
            local = time.localtime(moment)
            return (int(moment) + local.tm_gmtoff) // 86400
        return not entry["pin_at"] or day(self.clock.now()) - day(entry["pin_at"]) >= days

    # the three proofs

    async def prove(self, session: Session, seal: Seal, only_pin: bool = False) -> str:
        """A fresh proof for one action. Returns what it was."""
        kind, device = self._kind(seal), session.device
        self.core.pins.ready(device)
        if only_pin and kind != "pin":
            raise VpcError("need_pin", "This asks for the present PIN.")
        if kind == "passkey":
            self._show_passkey(session, seal)
        elif kind == "bio":
            self._show_token(session, seal, renew=False)
        else:
            # a browser with a passkey never by PIN alone. To change the PIN, the passkey that unlocked it counts
            if self.core.devices.has_passkey(device) and not (only_pin and self.core.sessions.by(device) != "pin"):
                raise self._passkey_first(device, "This browser proves itself with its passkey.")
            await self.core.pins.check(device, seal.data["pin"])
        self.core.sessions.get(session.sid)
        self.core.sessions.need(device)         # locked while the PIN was checked: it stays locked
        self.core.sessions.prove(device)
        return kind

    def _passkey_first(self, device: str, says: str) -> VpcError:
        """With the ways in of now: another window of this browser may have made the passkey since this one was told them."""
        return VpcError("refused", says, {"methods": self.core.pairing.methods(device)})

    def _show_token(self, session: Session, seal: Seal, renew: bool) -> str | None:
        if session.door != "tg":
            raise VpcError("refused", "The fingerprint works only in Telegram.")
        self.core.pins.usable()
        return self.core.devices.use_token(session.device, seal.data["bio"], renew)

    def _show_passkey(self, session: Session, seal: Seal) -> None:
        if session.door != "web":
            raise VpcError("refused", "A passkey works only in a browser.")
        known = self.core.devices.passkeys(passkey.rp_id(session.origin))
        cred, count = passkey.prove(seal.data["passkey"], known, self._challenge(session), session.origin)
        self.core.devices.link_passkey(session.device, cred, {"count": count})

    def _challenge(self, session: Session) -> bytes:
        """The question that was asked, once: whatever comes of the answer, it is spent."""
        asked, session.challenge = session.challenge, None
        if not asked or asked[1] <= self.clock.now():
            raise VpcError("refused", "The passkey took too long. Try again.")
        return asked[0]

    # fingerprint and passkey: setting them up

    async def bio_enroll(self, sid: str, seal: dict) -> dict:
        """Only on the page of the first PC: a page that another PC delivers must never get at the tokens."""
        session = self.core.sessions.get(sid)
        self._may_control(session)
        self.core.sessions.need(session.device)     # a PIN that was sealed before a lock makes no fingerprint after it
        opened = self.open(session, seal)
        first = self.config.origins[0]
        if session.door != "tg" or session.origin != first \
                or self.core.devices.get(session.device)["origin"] != first:
            raise VpcError("refused", "The fingerprint can be set up only in Telegram, on the first PC's page.")
        self.core.pins.ready(session.device)
        if "pin" not in opened.data:
            raise VpcError("need_pin", "The PIN is needed.")
        mark = self.core.sessions.mark(session.device)
        await self.core.pins.check(session.device, opened.data["pin"])
        self.core.sessions.get(sid)
        self.core.sessions.still(session.device, mark)      # no new fingerprint after "Lock everything"
        return {"reply": opened.reply({"bio": self.core.devices.new_token(session.device)})}

    def passkey_options(self, sid: str) -> dict:
        session = self._browser(sid)
        challenge = os.urandom(32)
        session.challenge = (challenge, self.clock.now() + CHALLENGE_LIFE)
        rp = passkey.rp_id(session.origin)
        known = list(self.core.devices.passkeys(rp))
        return {"challenge": b64u(challenge), "rp_id": rp, "user_id": self.core.store.devices["user_id"],
                "user_name": self.config.pc, "exclude": known, "allow": known}

    async def passkey_register(self, sid: str, seal: object, **given) -> bool:
        """With the PIN, as the fingerprint: a new passkey opens this browser alone later and proves `D` actions.
        Not by `prove`: that refuses the PIN of a browser which has a passkey already."""
        session = self._browser(sid)
        self._may_control(session)
        self.core.sessions.need(session.device)
        if self.core.devices.get(session.device)["temp"]:
            raise VpcError("refused", TODAY)
        opened = None if seal is None else self.open(session, seal)
        self.core.pins.ready(session.device)
        if not opened or "pin" not in opened.data:
            raise VpcError("need_pin", "The PIN is needed.")
        mark = self.core.sessions.mark(session.device)
        await self.core.pins.check(session.device, opened.data["pin"])
        self.core.sessions.get(sid)
        self.core.sessions.still(session.device, mark)
        self.core.sessions.need(session.device)
        cred, entry = passkey.register(given, self._challenge(session), session.origin)
        known = self.core.store.devices["passkeys"]
        if cred in known or len(known) >= PASSKEYS_MAX:
            raise VpcError("refused", "This passkey is known already." if cred in known else "Too many passkeys.")
        self.core.devices.link_passkey(session.device, cred, entry)
        return True

    def _may_control(self, session: Session) -> None:
        if not self.core.devices.controls(self.core.devices.get(session.device)):
            raise VpcError("need_phone", PHONE)

    def _browser(self, sid: str) -> Session:
        session = self.core.sessions.get(sid)
        if session.door != "web":
            raise VpcError("refused", "A passkey works only in a browser.")
        return session
