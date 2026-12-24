"""What the app unlocked it locks again when he leaves (contracts 7): the desktop and Face Guard.

He has left when his last screen view is closed or paused for 60 s; a device that watched no screen, when its last
connection is gone for 60 s. It is noted on the disk before the handler unlocks anything, so that after a crash the
next start locks. A lock that fails is tried again until it holds. Unlocking and locking one thing never overlap:
otherwise a lock that ends late would take the note of an unlock that came after it."""
import asyncio
import contextlib
import logging

from .context import Ctx, VpcError
from .env import desktop

log = logging.getLogger("vpc.agent")
PAIRS = {"power.unlock": "power.lock", "guard.unlock": "guard.lock"}
LEFT = 60
AHEAD = 60                              # so long before its end an unlock of Face Guard is asked for again


class _Device:
    streamed = False                    # has it watched a screen since the unlock
    left: float | None = None


class _Open:
    def __init__(self):
        self.devices: dict[str, _Device] = {}
        self.until: float | None = None
        self.renewing = self.locking = False


class Relock:
    def __init__(self, app):
        self.app = app
        self.open: dict[str, _Open] = {}
        self._turns = {act: asyncio.Lock() for act in PAIRS}

    def _note(self, act: str, is_open: bool) -> None:
        noted = set(self.app.state.get("open") or [])
        after = noted | {act} if is_open else noted - {act}
        if after != noted:
            self.app.state["open"] = sorted(after)

    # unlocking

    async def unlock(self, ctx: Ctx, args: dict):
        """Runs power.unlock or guard.unlock, which vpc-root has allowed, and remembers it when it changed something."""
        act = ctx.act
        async with self._turns[act]:
            self._note(act, True)
            try:
                data = await self.app.dispatch.run(ctx, args, line=False)
            except VpcError as error:
                if error.code == "timeout":
                    self._opened(ctx, None)
                elif act not in self.open:
                    self._note(act, False)      # the handler says that it did nothing
                raise
            except BaseException:
                self._opened(ctx, None)         # nobody knows how far it came
                raise
            known = data if isinstance(data, dict) else {}
            if act in self.open or known.get("changed"):
                self._opened(ctx, known.get("until"))
            else:
                self._note(act, False)
            return data

    def _opened(self, ctx: Ctx, until: float | None) -> None:
        entry = self.open.setdefault(ctx.act, _Open())
        entry.until = until or entry.until
        entry.devices[ctx.device] = _Device()
        if ctx.unlocked:
            self.look()
        else:                                   # locked or cut off meanwhile
            self.ended(ctx.device)

    async def _renew(self, act: str, entry: _Open) -> None:
        """Face Guard locks by itself after a while. While he watches, that is put off."""
        now, until = self.app.clock.now, 0
        try:
            async with self._turns[act]:
                if self.open.get(act) is not entry or not entry.devices:
                    return
                data = await self.app.dispatch.run(Ctx(self.app, act=act), {}, line=False)
                until = data.get("until") or 0
        except Exception as error:
            log.error("%s could not be renewed (%s)", act, error)
        finally:
            entry.until = until if until > now() + AHEAD else now() + AHEAD + 10
            entry.renewing = False

    # leaving

    def look(self) -> None:
        """At every change of a screen or a connection, and once a second."""
        now = self.app.clock.mono()
        for act, entry in list(self.open.items()):
            streams = False
            for name, device in list(entry.devices.items()):
                watching = self.app.sockets.watching(name)
                streams |= watching
                device.streamed |= watching
                if watching or (not device.streamed and self.app.connected(name)):
                    device.left = None
                elif device.left is None:
                    device.left = now
                elif now - device.left >= LEFT:
                    del entry.devices[name]
            if not entry.devices:
                self._lock(act, entry)
            elif streams and entry.until and self.app.clock.now() >= entry.until - AHEAD and not entry.renewing:
                entry.renewing = True
                self.app.spawn(self._renew(act, entry))

    def ended(self, device: str | None) -> None:
        """The app unlock of this device is over: at once, without the 60 s."""
        for act, entry in self.open.items():
            if entry.devices.pop(device, None) and not entry.devices:
                self._lock(act, entry)

    def everything(self) -> None:
        for act, entry in self.open.items():
            entry.devices.clear()
            self._lock(act, entry)

    def recover(self) -> None:
        """At the start: whatever is still noted as open is locked."""
        for act in self.app.state.get("open") or []:
            if act in PAIRS and act not in self.open:
                self.open[act] = _Open()
        self.everything()

    # locking

    def turn(self, act: str):
        """What Dispatch holds while it runs any action, so that a Lock by hand waits its turn too."""
        mine = next((self._turns[unlock] for unlock, lock in PAIRS.items() if lock == act), None)
        return mine or contextlib.nullcontext()

    def locked(self, act: str) -> None:
        """power.lock or guard.lock has run, whoever asked for it: nothing of the app's is open any more."""
        for unlock, lock in PAIRS.items():
            if lock == act and unlock in self.open:
                self.open.pop(unlock)
                self._note(unlock, False)

    def _lock(self, act: str, entry: _Open) -> None:
        if not entry.locking:
            entry.locking = True
            self.app.spawn(self._locking(act, entry))

    async def _locking(self, act: str, entry: _Open) -> None:
        delay = 2
        try:
            while self.open.get(act) is entry and not entry.devices:        # else he has unlocked it again
                try:
                    await self.app.dispatch.run(Ctx(self.app, act=PAIRS[act]), {})
                except Exception as error:
                    if await self._logged_out(act, error):
                        self.locked(PAIRS[act])
                        return
                    log.error("%s failed, it is tried again in %s s (%s)", PAIRS[act], delay, error)
                    await asyncio.sleep(delay)
                    delay = min(delay * 2, 60)
        finally:
            entry.locking = False

    @staticmethod
    async def _logged_out(act: str, error: Exception) -> bool:
        """After a log-out there is no desktop left to lock, and the next one who logs in is somebody else."""
        if act != "power.unlock" or getattr(error, "code", "") != "not_supported":
            return False
        try:
            return not await desktop()
        except VpcError:
            return False
