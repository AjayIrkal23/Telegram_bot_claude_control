"""Changes with a way back (contracts 11). The agent's own (`rev-a`) go back here after 60 s without Keep; those of
vpc-root are only known here, so that every browser hears of them and only one change waits at a time."""
import asyncio
import importlib
import logging
import secrets
from collections.abc import Callable

from ..common.protocol import VpcError
from .context import Ctx, settled

log = logging.getLogger("vpc.agent")
OPEN = ("applying", "pending")
STEP = 30                               # seconds that save, apply, restore or keep may take
TRIES = 6                               # to take a change back, 10 s apart
HOME = "vpc.agent."                     # the modules a restore function may live in


class Change:
    def __init__(self, what: str, seconds: int, state: str = "applying"):
        self.id = "c" + secrets.token_hex(6)
        self.what, self.seconds, self.state, self.msg = what, seconds, state, None
        self.ends: float | None = None          # on the agent's mono clock, from the moment it holds
        self.decision: str | None = None
        self.by: Ctx | None = None              # whose Keep or Undo it was; vpc-root tells the chat when nobody's
        self.decided, self.over = asyncio.Event(), asyncio.Event()

    def shown(self, now: float = 0) -> dict:
        left = self.seconds if self.ends is None else max(0, round(self.ends - now))
        return {"id": self.id, "kind": "rev", "what": self.what, "net": False, "seconds_left": left,
                "state": self.state, "keep_act": "change.keep", "undo_act": "change.undo"} | (
                    {"msg": self.msg} if self.msg else {})


def _name(restore: Callable) -> str:
    """How a restore function is found again after a crash."""
    module, name = getattr(restore, "__module__", ""), getattr(restore, "__qualname__", "")
    if not module.startswith(HOME) or getattr(importlib.import_module(module), name, None) is not restore:
        raise TypeError("restore of ctx.guard has to be a function of a module of vpc.agent: after a crash only its "
                        "name is left")
    return f"{module}:{name}"


async def _step(function: Callable, *args):
    return await asyncio.wait_for(settled(function(*args)), STEP)


def _words(error: Exception, otherwise: str) -> str:
    log.error("%s", otherwise, exc_info=error)
    return error.msg if isinstance(error, VpcError) else otherwise


class Changes:
    def __init__(self, app):
        self.app = app
        self.own: Change | None = None
        self._left = self._noted()              # from before this start; they go back first
        self._root: dict[str, tuple[dict, float]] = {}          # id -> (change, when it came)

    # what every browser hears

    def all(self) -> list[dict]:
        """What is under way, with the seconds that are left now."""
        now = self.app.clock.mono()
        shown = [change | {"seconds_left": max(0, round((change.get("seconds_left") or 0) - (now - came)))}
                 for change, came in self._root.values()]
        return shown + ([self.own.shown(now)] if self.own else [])

    def greet(self, session) -> None:
        for change in self.all():
            session.out.put({"t": "change", "change": change}, key=("change", change["id"]))

    def _tell(self, change: dict) -> None:
        self.app.broadcast({"t": "change", "change": change}, key=("change", change["id"]))

    def from_root(self, change: dict) -> bool:
        """True when it has just been applied and can only be kept over new sockets."""
        number, state = change.get("id"), change.get("state")
        before = self._root.get(number, ({}, 0))[0].get("state")
        if state in OPEN:
            self._root[number] = (change, self.app.clock.mono())
        else:
            self._root.pop(number, None)
        self._tell(change)
        return bool(change.get("net")) and state == "pending" and before != "pending"

    def root_lost(self) -> None:
        self._root.clear()

    def busy(self) -> bool:
        return self.own is not None or bool(self._left) or any(
            change.get("kind") != "count" for change, _ in self._root.values())

    # the agent's own

    def _noted(self) -> dict:
        """Nothing when the file is damaged: that must not keep the agent from starting."""
        noted = self.app.state.get("changes")
        return dict(noted) if isinstance(noted, dict) else {}

    def _note(self, change_id: str, entry: dict | None) -> None:
        """On the disk, so that a crash does not lose the way back."""
        noted = self._noted()
        noted.pop(change_id, None)
        self.app.state["changes"] = noted | ({change_id: entry} if entry else {})

    def _forget(self, change_id: str) -> bool:
        """False when the disk did not take it: the next start then takes the change back."""
        try:
            self._note(change_id, None)
        except OSError as error:
            log.error("the note of a change cannot be taken away (%s)", type(error).__name__)
            return False
        return True

    async def guard(self, ctx: Ctx, kind: str, what: str, seconds: int, save: Callable, apply: Callable,
                    restore: Callable, keep: Callable | None) -> dict:
        if kind not in ("rev", "rev-a"):
            raise ValueError(f"the agent has no change of kind {kind!r}")
        name = _name(restore)
        if self.busy():
            raise VpcError("busy", "Another change is still waiting for Keep.")
        change = self.own = Change(what, seconds)
        try:
            saved = await _step(save)
            self._note(change.id, {"what": what, "restore": name, "saved": saved})
        except BaseException:
            self.own = None
            raise
        shown = change.shown()
        self._tell(shown)
        self.app.spawn(self._live(ctx, change, apply, restore, saved, keep))
        return {key: shown[key] for key in ("id", "kind", "what", "net", "keep_act", "undo_act")} | {"seconds": seconds}

    async def _live(self, ctx: Ctx, change: Change, apply, restore, saved, keep) -> None:
        clock = self.app.clock
        try:
            if not await clock.wait(change.decided, 1):         # the answer goes out first; Undo may come before it
                try:
                    await _step(apply)
                    change.state, change.ends = "pending", clock.mono() + change.seconds
                    self._tell(change.shown(clock.mono()))
                    await clock.wait(change.decided, change.seconds)
                except Exception as error:
                    change.state, change.msg = "failed", _words(error, "This change could not be applied.")
                    change.by = ctx             # he sees it in the app: no message in the chat
            change.decided.set()                # from here on a Keep comes too late
            if change.decision == "keep" and change.state == "pending":
                await self._keep(change, keep)
            else:
                await self._back(change, restore, saved)
        finally:
            self.own = None
            self._tell(change.shown(clock.mono()))
            change.over.set()

    async def _keep(self, change: Change, keep) -> None:
        change.state = "kept"
        if not self._forget(change.id):                 # from here on a restart leaves it as it is
            change.msg = "It holds now, but this could not be noted: a restart would take it back."
        try:
            if keep:
                await _step(keep)
        except Exception as error:
            change.msg = _words(error, "It holds now, but it could not be saved for later.")
        await change.by.root.log("change_kept", {"what": change.what})

    async def _back(self, change: Change, restore, saved) -> None:
        for left in reversed(range(TRIES)):
            try:
                await _step(restore, Ctx(self.app), saved)
                if change.state != "failed":            # else msg says why it could not be applied
                    change.state, change.msg = "reverted", None
                failed = {}
                break
            except Exception as error:
                change.msg = _words(error, "This change could not be taken back.")
                if left:
                    await self.app.clock.sleep(10)
        else:
            change.state, failed = "failed", {"code": "failed"}
        self._forget(change.id)
        await (change.by or self.app.ctx).root.log("change_reverted", {"what": change.what} | failed)

    async def decide(self, ctx: Ctx, change_id: str, decision: str) -> None:
        """Keep or Undo, from any browser. Returns when it is done."""
        change = self.own
        if change is None or change.id != change_id or change.decided.is_set() or (
                decision == "keep" and change.state != "pending"):
            raise VpcError("not_found", "This change is over already.")
        change.decision, change.by = decision, ctx
        change.decided.set()
        await change.over.wait()
        if change.msg:
            raise VpcError("failed", change.msg)

    async def recover(self) -> None:
        """At the start: what was still waiting for Keep goes back now."""
        for change_id, entry in list(self._left.items()):
            change = self.own = Change("", 0, "pending")
            change.id = change_id
            change.decided.set()
            try:
                change.what, saved = entry["what"], entry["saved"]
                module, _, name = entry["restore"].partition(":")
                if not module.startswith(HOME):
                    raise ImportError(module)
                restore = getattr(importlib.import_module(module), name)
            except Exception:
                log.exception("the way back of %r does not load; it stays noted for the next start", change.what)
            else:
                await self._back(change, restore, saved)
                self._tell(change.shown())
            finally:
                self.own = None
                del self._left[change_id]
