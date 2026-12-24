"""Nonces, sessions and unlocks (contracts 7 and 8). A session is one browser connection; the unlock belongs to the
device. All of it lives in memory only: after a restart everybody proves himself again."""
import os

from vpc.common.protocol import VpcError, b64u

NONCE_LIFE, NONCES_MAX, PER_DEVICE = 60, 10_000, 16
IDLE_REASON, END_REASON = "idle", "expired"


class Session:
    def __init__(self, device: str, door: str, origin: str, now: float):
        self.raw = os.urandom(16)
        self.sid = b64u(self.raw)
        self.device, self.door, self.origin, self.opened = device, door, origin, now
        self.seq = self.sealed = 0              # the last number of a signed action, and of a seal
        self.challenge: tuple[bytes, float] | None = None
        self.passkey_at: float | None = None    # a passkey was shown, and the daily PIN is still to come

    def next_seal(self, number: int) -> None:
        if number <= self.sealed:
            raise VpcError("bad_args", "This was sent before.")
        self.sealed = number


class Unlock:
    def __init__(self, now: float, by: str, long: bool, last: float):
        self.used, self.by, self.long, self.last = now, by, long, last

    def until(self, idle: float) -> float:
        return self.last if self.long else min(self.last, self.used + idle)


class Sessions:
    def __init__(self, core):
        self.core, self.clock = core, core.clock
        self._nonces: dict[str, float] = {}                     # nonce -> when it ends
        self._all: dict[str, Session] = {}
        self._gone: dict[str, str] = {}                         # the last sessions that ended -> their device
        self._unlocks: dict[str, Unlock] = {}                   # device -> its unlock
        self._proved: dict[str, float] = {}                     # device -> its last PIN, fingerprint or passkey

    # nonces

    def nonce(self) -> str:
        while len(self._nonces) >= NONCES_MAX:
            del self._nonces[next(iter(self._nonces))]
        nonce = b64u(os.urandom(32))
        self._nonces[nonce] = self.clock.now() + NONCE_LIFE
        return nonce

    def check_nonce(self, nonce: str, use: bool = False) -> None:
        """use: it is spent, whatever comes of it."""
        end = self._nonces.pop(nonce, 0) if use else self._nonces.get(nonce, 0)
        if end <= self.clock.now():
            raise VpcError("bad_args", "The connection took too long. Try again.")

    def keep_nonce(self, nonce: str, until: float) -> None:
        if nonce in self._nonces:
            self._nonces[nonce] = max(self._nonces[nonce], until)

    # sessions

    def begin(self, device: str, door: str, origin: str) -> Session:
        older = self.of_device(device)
        for session in older[:max(0, len(older) - PER_DEVICE + 1)]:
            self.end(session.sid)
        session = Session(device, door, origin, self.clock.now())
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
                self.core.devices.remove(session.device, "only for today")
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
        for session in self.of_device(device):
            self._forget(session.sid)
            self.core.emit({"event": "locked", "sid": session.sid, "reason": reason})

    # the unlock

    def unlock(self, device: str, by: str) -> float:
        """by: pin, bio, passkey, or number (a browser that was let in from a phone). Returns its end."""
        switches, now = self.core.config.switches, self.clock.now()
        entry = self.core.devices.get(device)
        long = entry["phone"] and by in ("bio", "passkey")
        self._unlocks[device] = Unlock(now, by, long, now + switches["unlock_hours"] * 3600)
        self.prove(device)
        return self.until(device)

    def until(self, device: str) -> float | None:
        """When the unlock ends, None when there is none."""
        unlock = self._unlocks.get(device)
        if not unlock:
            return None
        until = unlock.until(self.core.config.switches["idle_minutes"] * 60)
        return until if until > self.clock.now() else None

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

    def lock(self, device: str, reason: str) -> None:
        """Ends the unlock of a device; its sessions stay and show the lock."""
        self._proved.pop(device, None)
        was_open = self._unlocks.pop(device, None)
        for session in self.of_device(device):
            session.passkey_at = None
            self.core.tickets.close(session.sid)
            if was_open:
                self.core.emit({"event": "locked", "sid": session.sid, "reason": reason})

    def lock_all(self) -> None:
        self._unlocks.clear()
        self._proved.clear()
        for session in self._all.values():
            session.passkey_at = session.challenge = None
            self.core.tickets.close(session.sid)

    def sweep(self) -> None:
        now = self.clock.now()
        self._nonces = {nonce: end for nonce, end in self._nonces.items() if end > now}
        for device, unlock in list(self._unlocks.items()):
            if self.until(device) is None:
                self.lock(device, END_REASON if unlock.last <= now else IDLE_REASON)
                self.core.audit.write("lock", {"reason": END_REASON if unlock.last <= now else IDLE_REASON}, device)
