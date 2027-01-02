"""The two records that sessions.py keeps: a browser connection, and the unlock of a device."""
import os

from vpc.common.protocol import VpcError, b64u


class Session:
    def __init__(self, device: str, door: str, origin: str, now: float):
        self.raw = os.urandom(16)
        self.sid = b64u(self.raw)
        self.device, self.door, self.origin, self.opened = device, door, origin, now
        self.seq = self.sealed = 0              # the last number of a signed action, and of a seal
        self.challenge: tuple[bytes, float] | None = None
        self.passkey_at: float | None = None    # a passkey was shown, and the daily PIN is still to come
        self.looks = False                      # it may look without an unlock, by the web login or a pass
        self.new_epoch()

    def new_epoch(self) -> str:
        """A signed action names it: one that was held back cannot be handed in after a lock and the next unlock."""
        self.epoch = b64u(os.urandom(6))
        return self.epoch

    def next_seal(self, number: int) -> None:
        if number <= self.sealed:
            raise VpcError("bad_args", "This was sent before.")
        self.sealed = number


class Unlock:
    def __init__(self, now: float, by: str, long: bool, last: float):
        self.used, self.by, self.long, self.last = now, by, long, last

    def until(self, idle: float) -> float:
        return self.last if self.long else min(self.last, self.used + idle)
