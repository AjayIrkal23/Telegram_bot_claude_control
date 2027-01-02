"""Runs the watchers, each at its own pace, and only while a device wants to hear of what it looks for."""
import hashlib
import logging
import os

from ..config import Saved
from ..context import VpcError
from .away import Away
from .disks import Disks
from .jobs import Jobs
from .terms import Terms

log = logging.getLogger("vpc.agent")
ASK = 30


class Notes(Saved):
    """A full disk must not keep the watchers from saying that it is full: what cannot be written stays in memory."""

    def save(self) -> None:
        try:
            super().save()
        except OSError as error:
            log.warning("watch.json could not be written (%s)", type(error).__name__)


class Watch:
    """watch.json holds what a restart must not forget: what was told already, and what is being waited for."""

    def __init__(self, app):
        self.app, self.clock = app, app.clock
        self.saved = Notes(os.path.join(app.state_dir, "watch.json"))
        self.wanted: set[str] | None = None             # None: vpc-root has not said yet
        self.watchers = [Jobs(self), Terms(self), Disks(self), Away(self)]

    async def run(self) -> None:
        for watcher in self.watchers:
            self.app.spawn(self._keep(watcher))
        while True:
            try:
                self.wanted = set((await self.app.ctx.root.read("push"))["wanted"])
            except VpcError:
                pass                    # vpc-root is away for a moment: as before
            await self.clock.sleep(ASK)

    async def _keep(self, watcher) -> None:
        while True:
            await watcher.wait()
            if self.wanted is None:                     # what was noted is neither looked at nor thrown away
                continue
            if self.app.off or watcher.kind not in self.wanted:
                watcher.forget()
                continue
            try:
                await watcher.look()
            except VpcError as error:   # that part of the app does not run here, or did not answer
                log.debug("%s: %s", watcher.kind, error.code)
            except Exception:
                log.exception("the watcher for %s failed", watcher.kind)

    async def tell(self, kind: str, text: str, view: str = "", tag: str = "", silent: bool = False) -> bool | None:
        """False: nobody was told, so say it again: vpc-root is not there, or it has heard enough for this hour and what
        we see still holds then. None: what is said of a full disk, which lasts, may have reached no phone (none took it,
        or vpc-root did not answer in time); say it again tomorrow. Everything else counts as told: rather once too few
        than twice."""
        try:
            took = await self.app.ctx.root.notice(kind, text[:300], view, _mark(tag), silent)
        except VpcError as error:
            log.warning("a notification was not handed over (%s)", error.code)
            if kind == "disk" and error.code == "timeout":
                return None
            return not (error.code == "failed" or (error.code == "busy" and kind != "job"))
        return None if kind == "disk" and took is False else True


def _mark(tag: str) -> str:
    """vpc-root takes 60 characters. Two long paths that begin alike must not become one tag: the second message would
    take the place of the first."""
    return tag if len(tag) <= 60 else f"{tag[:43]}~{hashlib.sha256(tag.encode()).hexdigest()[:16]}"
