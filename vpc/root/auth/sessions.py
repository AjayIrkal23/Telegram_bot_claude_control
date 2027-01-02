"""Nonces, sessions and unlocks (contracts 7 and 8). A session is one browser connection; the unlock belongs to the
device. All of it lives in memory only: after a restart everybody proves himself again."""
import os

from vpc.common.protocol import VpcError, b64u

from .records import Session, Unlock

NONCE_LIFE, NONCES_MAX, PER_DEVICE = 60, 10_000, 16
IDLE_REASON, END_REASON = "idle", "expired"


class Sessions:
    def __init__(self, core):
        self.core, self.clock = core, core.clock
        self._nonces: dict[str, float] = {}                     # nonce -> when it ends
        self._logins: set[str] = set()                          # the nonces that a login has had
        self._all: dict[str, Session] = {}
        self._gone: dict[str, str] = {}                         # the last sessions that ended -> their device
        self._unlocks: dict[str, Unlock] = {}                   # device -> its unlock
        self._proved: dict[str, float] = {}                     # device -> its last PIN, fingerprint or passkey
        self._locks: dict[str | None, int] = {}                 # how often he locked a device; None: everything
        self._shut: set[str] = set()        # no page heard that its look ended, and the agent has been told

    # nonces

    def nonce(self) -> str:
        while len(self._nonces) >= NONCES_MAX:
            del self._nonces[next(iter(self._nonces))]
        nonce = b64u(os.urandom(32))
        self._nonces[nonce] = self.clock.now() + NONCE_LIFE
        return nonce

    def check_nonce(self, nonce: str, use: bool = False, login: bool = False) -> None:
        """use: it is spent, whatever comes of it. login: one login for a number, whose `auth` still follows (25.2)."""
        end = self._nonces.pop(nonce, 0) if use else self._nonces.get(nonce, 0)
        if end <= self.clock.now() or login and nonce in self._logins:
            raise VpcError("bad_args", "The connection took too long. Try again.")
        if login:
            self._logins = {n for n in self._logins if n in self._nonces} | {nonce}

    def keep_nonce(self, nonce: str, until: float) -> None:
        if nonce in self._nonces:
            self._nonces[nonce] = max(self._nonces[nonce], until)

    # sessions

    def begin(self, device: str, door: str, origin: str) -> Session:
        self.look_ended()                   # what ended since the last sweep is said before this page is there
        self._shut.discard(device)
        older = self.of_device(device)
        for session in older[:max(0, len(older) - PER_DEVICE + 1)]:
            self._cut(session, "revoked")       # it hears it and connects anew when he looks at it again
        session = Session(device, door, origin, self.clock.now())
        entry = self.core.devices.all.get(device)
        session.looks = bool(entry) and self.core.login.look_end(entry) is not None
        self._all[session.sid] = session
        return session

    def get(self, sid: object) -> Session:
        session = self._all.get(sid) if isinstance(sid, str) else None
        if not session or session.device not in self.core.devices.all:
            raise VpcError("locked", "This connection has ended.")
        return session

    def device_of(self, sid: str) -> str | None:
        """For the log, which also tells what happened just after a session ended."""
        return self._all[sid].device if sid in self._all else self._gone.get(sid)

    def of_device(self, device: str) -> list[Session]:
        return [s for s in self._all.values() if s.device == device]

    def _forget(self, sid: str) -> Session | None:
        session = self._all.pop(sid, None)
        if session:
            self._gone = dict([*self._gone.items(), (sid, session.device)][-200:])
            self.core.tickets.close(sid)
        return session

    def end(self, sid: str) -> None:
        """The browser has gone. An entry that was only for this session goes with its last one."""
        session = self._forget(sid)
        if not session:
            return
        entry = self.core.devices.all.get(session.device)
        if entry and not self.of_device(session.device):
            if entry["temp"]:
                self.core.devices.let_go(session.device, "only for today")
            else:
                self.core.devices.seen(session.device, save=self.until(session.device) is not None)

    def end_all(self) -> None:
        """The agent has gone, and every browser connection with it."""
        for sid in list(self._all):
            self.end(sid)

    def drop_device(self, device: str, reason: str) -> None:
        """Every session of this device ends, for good."""
        self._unlocks.pop(device, None)
        self._proved.pop(device, None)
        open_ones = list(self.of_device(device))
        for session in open_ones:
            self._cut(session, reason)
        # taken off, or a browser whose door he has closed; not one that is paired over its old pairing
        entry = self.core.devices.all.get(device)
        shut = not entry or (entry["door"] == "web" and not self.core.store.state["door"])
        if shut and not open_ones:
            self._tell_shut_out(device)

    def _tell_shut_out(self, device: str) -> None:
        """Where no `locked` reaches the agent: it may still hold addresses of this device's uploads, and a lock that
        somebody asked for ends those (contracts 22.6)."""
        self.core.emit({"event": "revoked", "device": device})

    def _cut(self, session: Session, reason: str) -> None:
        self._forget(session.sid)
        self.core.emit({"event": "locked", "sid": session.sid, "reason": reason})

    # the unlock

    def unlock(self, device: str, by: str) -> float:
        """by: pin, bio, passkey, or number (a browser that was let in from a phone). Returns its end."""
        switches, now = self.core.config.switches, self.clock.now()
        entry = self.core.devices.get(device)
        long = entry["phone"] and by in ("bio", "passkey")
        self._unlocks[device] = Unlock(now, by, long, now + switches["unlock_hours"] * 3600)
        if by != "number":                  # the number is his phone's proof, not one of this browser
            self.prove(device)
        return self.until(device)

    def until(self, device: str) -> float | None:
        """When the unlock ends, None when there is none."""
        unlock = self._unlocks.get(device)
        if not unlock:
            return None
        until = unlock.until(self.core.config.switches["idle_minutes"] * 60)
        entry = self.core.devices.all.get(device) or {}
        if (entry.get("login") or {}).get("only"):      # there by a pass alone: it ends with the last one (25.3)
            until = min(until, entry["login"]["until"])
        return until if until > self.clock.now() else None

    def _login_over(self, device: str) -> bool:
        """It had a right to look, and has none now (25.2)."""
        entry = self.core.devices.all.get(device)
        return bool(entry and entry.get("login")) and self.core.login.look_end(entry) is None

    def look_ended(self) -> None:
        """Tells every session that may not even look any more. Unlocked ones are never cut for it. A device without a
        page hears nothing, and the agent may still hold its upload addresses: it is named, once until its next page."""
        for session in list(self._all.values()):
            if session.looks and self.until(session.device) is None and self._login_over(session.device):
                session.looks = False
                self.core.tickets.close(session.sid)
                self.core.emit({"event": "locked", "sid": session.sid, "reason": "login"})
        for device in list(self.core.devices.all):
            if device not in self._shut and not self.of_device(device) and self.until(device) is None \
                    and self._login_over(device):
                self._shut.add(device)
                self._tell_shut_out(device)

    def until_wall(self, device: str) -> int | None:
        until = self.until(device)
        return None if until is None else self.clock.to_wall(until)

    def by(self, device: str) -> str | None:
        return self._unlocks[device].by if self.until(device) else None

    def need(self, device: str) -> None:
        if self.until(device) is None:
            raise VpcError("locked", "Unlock first.")

    def use(self, device: str) -> None:
        """He did something. A lock that has come cannot be put off afterwards."""
        if self.until(device) is not None:
            self._unlocks[device].used = self.clock.now()

    def prove(self, device: str) -> None:
        self._proved[device] = self.clock.now()

    def proved_within(self, device: str, minutes: int) -> bool:
        return minutes > 0 and self.clock.now() - self._proved.get(device, -1e12) <= minutes * 60

    def mark(self, device: str) -> tuple[int, int]:
        """Taken before something that waits; still() then tells whether it was locked meanwhile."""
        return self._locks.get(None, 0), self._locks.get(device, 0)

    def still(self, device: str, mark: tuple[int, int]) -> None:
        if self.mark(device) != mark:
            raise VpcError("locked", "It was locked meanwhile. Unlock again.")

    def lock(self, device: str, reason: str) -> None:
        """Ends the unlock of a device; its sessions stay and show the lock."""
        self._locks[device] = self._locks.get(device, 0) + 1
        heard = device in self._unlocks and bool(self.of_device(device))
        self._end(device, reason)
        if not heard:                       # it had locked itself before, or no page of it is open
            self._tell_shut_out(device)

    def _end(self, device: str, reason: str, ran_out: bool = False) -> None:
        """ran_out: nobody asked for it. A lock by hand says the reason `expired` too, so its event says `asked`."""
        self._proved.pop(device, None)
        was_open = self._unlocks.pop(device, None)
        if was_open and self._login_over(device):
            reason = "login"
        for session in self.of_device(device):
            session.passkey_at = None
            session.new_epoch()
            self.core.tickets.close(session.sid, ran_out and reason != "login")     # login: may not even look
            if was_open:
                session.looks = session.looks and reason != "login"
                self.core.emit({"event": "locked", "sid": session.sid, "reason": reason,
                                **({} if ran_out else {"asked": True})})

    def lock_all(self) -> None:
        self._locks[None] = self._locks.get(None, 0) + 1
        self._unlocks.clear()
        self._proved.clear()
        for session in self._all.values():
            session.passkey_at = session.challenge = None
            session.new_epoch()
            self.core.tickets.close(session.sid)

    def sweep(self) -> None:
        now = self.clock.now()
        self._nonces = {nonce: end for nonce, end in self._nonces.items() if end > now}
        for device, unlock in list(self._unlocks.items()):
            if self.until(device) is None:
                reason = END_REASON if unlock.last <= now else IDLE_REASON
                self._end(device, reason, ran_out=True)
                self.core.audit.write("lock", {"reason": reason}, device)
        self.look_ended()                   # 30 days, or the hour of a pass
