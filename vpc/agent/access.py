"""What a browser may do now (contracts 5.4, 25): everything with an unlock, level L alone while it only signed in with
the password, and nothing once that login has ended."""
from ..common.protocol import VpcError


class Access:
    """Mixed into Session, which has app, sid, device, until and set_unlocked()."""

    look_until: float | None = None             # until when the password alone lets it look
    blind = False                               # it has been told `locked` with the reason `login`

    @property
    def unlocked(self) -> bool:
        return self.until is not None

    @property
    def looking(self) -> bool:
        return self.look_until is not None and self.app.clock.now() < self.look_until

    @property
    def looks_only(self) -> bool:
        """It signed in, and his phone has not confirmed it yet (25.4)."""
        return self.device.get("control") is False and not self.unlocked

    def look(self, until: float | None) -> None:
        self.look_until, self.blind = until, self.blind and until is None

    def needs_unlock(self, level: str) -> bool:
        """What a locked page of his Telegram is shown unasked too: level L, its changes and questions."""
        return level != "L" or self.device["door"] != "tg"

    def may_see(self, level: str) -> bool:
        """Without an unlock: level L, for his Telegram and for a browser while its login holds."""
        return not self.needs_unlock(level) or level == "L" and self.looking

    async def allow(self, level: str) -> None:
        """Asks vpc-root whether this device is unlocked now. Raises `locked`, or `need_pin_setup` without a PIN."""
        if self.may_see(level):
            return
        answer = await self.app.root.call("check", sid=self.sid)
        self.set_unlocked((answer.get("unlocked_until") or float("inf")) if answer.get("unlocked") else None)
        if "look_until" in answer:
            self.look(answer["look_until"])
        if not self.unlocked and not self.may_see(level):
            if not (await self.app.root.call("hello")).get("pin_set"):
                raise VpcError("need_pin_setup", f"{self.app.pc} has no PIN yet.")
            raise VpcError("locked", f"{self.app.pc} is locked.")
