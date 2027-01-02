"""Changes with a way back (contracts 11): `rev` goes back after 60 s unless he keeps it, `timed` always goes back,
`count` is a restart or power off that can still be cancelled."""
import asyncio
import json
import secrets

from vpc.common.protocol import VpcError

from .wayback import WayBack

APPLY_MAX, LATE, DOWN_MAX = 40, 5, 120
SCHEDULED = ["busctl", "--json=short", "get-property", "org.freedesktop.login1", "/org/freedesktop/login1",
             "org.freedesktop.login1.Manager", "ScheduledShutdown"]
_LOGIND = {"reboot": "Restart", "soft-reboot": "Restart", "kexec": "Restart", "poweroff": "Power off",
           "halt": "Power off"}


class Change:
    def __init__(self, kind: str, what: str, seconds: float, end: float, apply=None, keep=None,
                 undo: dict | None = None):
        self.id = secrets.token_hex(6)
        self.kind, self.what, self.seconds, self.end = kind, what, seconds, end
        self.apply, self.keep, self.undo, self.point = apply, keep, undo or {}, ""
        self.state, self.msg, self.busy = "applying", "", False
        self.applied = self.applied_wall = float("inf")


class Changes:
    def __init__(self, core):
        self.core, self.config, self.clock = core, core.config, core.clock
        self.way = WayBack(core)
        self.ready = False                      # what an earlier run has left behind goes back first
        self._now: dict[str, Change] = {}

    def public(self, change: Change) -> dict:
        out = {"id": change.id, "kind": change.kind, "what": change.what, "net": change.kind != "count",
               "seconds": change.seconds, "seconds_left": max(0, round(change.end - self.clock.now())),
               "state": change.state}
        if change.msg:
            out["msg"] = change.msg
        if change.kind == "rev":
            out["keep_act"] = "change.keep_root"
        if change.kind != "timed":
            out["undo_act"] = "change.undo_root" if change.kind == "rev" else "power.cancel"
        return out

    def all(self) -> list[dict]:
        return [self.public(change) for change in self._now.values()]

    def _tell(self, change: Change, state: str, msg: str = "") -> None:
        change.state, change.msg = state, msg
        self.core.emit({"event": "change", **self.public(change)})

    def _end(self, change: Change, state: str, msg: str = "", device: str | None = None, stuck: bool = False) -> None:
        """stuck: it could not be put back, and the PC is not as it was."""
        self._now.pop(change.id, None)
        self._tell(change, state, msg)
        if change.kind != "count":
            detail = {"what": change.what, **({"msg": msg} if msg else {}), **({"code": "failed"} if stuck else {})}
            self.core.audit.write("change_kept" if state == "kept" else "change_reverted", detail, device)

    def _said(self, error: Exception, default: str) -> str:
        """For the app: the text of our own errors, never that of an unknown one."""
        if isinstance(error, VpcError):
            return error.msg
        if not isinstance(error, asyncio.TimeoutError):
            self.core.broke(error)
        return default

    async def start(self, kind: str, what: str, seconds: float, devices=(), prepare=None, apply=None,
                    undo: dict | None = None, keep=None, new_profiles: bool = False) -> dict:
        """What rctx.guard does; context.py says what the arguments mean. Answers before anything is applied."""
        if kind not in ("rev", "timed", "count"):
            raise ValueError("no such kind of change")
        if kind != "count" and not self.ready:
            raise VpcError("busy", "One moment, an earlier change is being taken back.")
        if any((c.kind == "count") == (kind == "count") for c in self._now.values()):
            raise VpcError("busy", "It is planned already. Cancel that first." if kind == "count"
                           else "Another change is still waiting. Keep it or take it back first.")
        change = Change(kind, what, seconds, self.clock.now() + seconds, apply, keep, undo)
        self._now[change.id] = change           # before the first await: two at once cannot both get here
        try:
            if prepare:
                change.undo = {**change.undo, **(await prepare() or {})}
        except BaseException:
            del self._now[change.id]
            raise
        if kind == "count":
            change.end = self.clock.now() + seconds
            self._tell(change, "pending")
        else:
            self.core.spawn(self._make(change, devices, new_profiles))
        return self.public(change)

    async def _make(self, change: Change, devices, new_profiles: bool) -> None:
        await asyncio.sleep(1)                  # the answer has left before the line may break
        try:
            await self.way.arm(change, devices, new_profiles)
        except Exception as error:
            self._end(change, "failed", self._said(error, "Nothing was changed."))
            return
        change.end = self.clock.now() + change.seconds
        try:
            await asyncio.wait_for(change.apply(), min(APPLY_MAX, change.seconds))
        except Exception as error:
            await self._back(change, "failed", self._said(error, "It did not work and was taken back."))
            return
        change.applied, change.applied_wall = self.clock.now(), self.clock.wall()
        self._tell(change, "pending")

    async def _back(self, change: Change, state: str, msg: str = "", device: str | None = None) -> None:
        change.busy = True
        try:
            wrong = await self.way.back(change)
        except Exception as error:
            wrong = self._said(error, "the way back broke")
        if wrong:
            state, msg = "failed", f"It could not be put back: {wrong}"
        self._end(change, state, msg, device, stuck=bool(wrong))
        if wrong or (change.kind == "rev" and state == "reverted" and device is None):
            self.core.notices.reverted(change.what, stuck=bool(wrong))

    def _get(self, change_id: str) -> Change:
        change = self._now.get(change_id)
        if not change or change.kind == "count":
            raise VpcError("not_found", "That change is over.")
        if change.state != "pending" or change.busy:
            raise VpcError("busy", "One moment, it is still being made.")
        return change

    async def keep_it(self, change_id: str, opened: float, opened_at: float, device: str) -> None:
        """opened: when vpc-root saw this session begin; opened_at: when the agent says that its socket was opened."""
        change = self._get(change_id)
        if change.kind != "rev":
            raise VpcError("refused", "That goes back by itself.")
        if not (opened > change.applied and opened_at > change.applied_wall):
            raise VpcError("refused", "Keep works only over a connection that was opened after the change.")
        if self.clock.now() >= change.end:
            raise VpcError("refused", "It is going back already.")
        change.busy = True
        try:
            kept = await self.way.keep(change)
        except Exception as error:
            raise VpcError("failed", self._said(error, "It could not be kept.")) from None
        finally:
            change.busy = False
        if not kept:
            raise VpcError("refused", "It has gone back already.")
        self._end(change, "kept", device=device)

    async def undo_it(self, change_id: str, device: str) -> None:
        await self._back(self._get(change_id), "reverted", device=device)

    # restart and power off

    async def cancel(self) -> bool:
        """What power.cancel does: ends the countdown and runs its `undo`. False when none was planned."""
        await self.look()
        change = next((c for c in self._now.values() if c.kind == "count"), None)
        if not change:
            return False
        if change.busy:
            raise VpcError("refused", "It is too late, it has begun.")
        if change.state != "pending":           # still in prepare: `shutdown -c` would run before `shutdown -r`
            raise VpcError("busy", "One moment, it is still being planned.")
        for argv in change.undo.get("run", []):
            await self.way.command(argv)        # one that fails says so, and the restart stays shown as planned
        self._end(change, "cancelled")
        return True

    async def look(self) -> None:
        """A restart that logind has planned and we do not know: from before our own restart, or from somebody at the
        PC. Asked whenever a session begins."""
        if any(c.kind == "count" for c in self._now.values()):
            return
        try:
            _, out, _ = await self.core.run(SCHEDULED, timeout=5)
            kind, usec = json.loads(out)["data"]
            seconds = usec / 1e6 - self.clock.wall()
        except (VpcError, ValueError, KeyError, TypeError):
            return
        if kind in _LOGIND and seconds > 0 and not any(c.kind == "count" for c in self._now.values()):
            change = Change("count", _LOGIND[kind], round(seconds), self.clock.now() + seconds,
                            undo={"run": [["shutdown", "-c"]]})
            self._now[change.id] = change
            self._tell(change, "pending")

    async def _run_down(self, change: Change) -> None:
        change.busy = True
        self._tell(change, "applying")
        try:
            if change.apply:
                await change.apply()
        except Exception as error:
            self._end(change, "failed", self._said(error, "It did not work."))

    def sweep(self) -> None:
        now = self.clock.now()
        for change in list(self._now.values()):
            late = now - change.end
            if change.kind == "count" and late >= DOWN_MAX:
                # the PC still runs: somebody has stopped it, or the time of day was set back, and logind, which goes by
                # that, would do it months from now
                self._end(change, "cancelled")
                for argv in change.undo.get("run", []):
                    self.core.spawn(self.way.quiet(argv))
            elif late < 0 or change.busy or change.state != "pending":
                continue
            elif change.kind == "count":
                change.busy = True
                self.core.spawn(self._run_down(change))
            elif self.config.record or late >= LATE or self.way.went_back(change):
                change.busy = True              # the timer did it, or it did not come and we do it
                self.core.spawn(self._back(change, "reverted"))
