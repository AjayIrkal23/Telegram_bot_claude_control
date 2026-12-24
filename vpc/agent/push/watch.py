"""Runs the watchers, each at its own pace, and only while a device wants to hear of what it looks for."""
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


class Watch:
    """watch.json holds what a restart must not forget: what was told already, and what is being waited for."""

    def __init__(self, app):
        self.app, self.clock = app, app.clock
        self.saved = Saved(os.path.join(app.state_dir, "watch.json"))
        self.wanted: set[str] = set()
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
            if self.app.off or watcher.kind not in self.wanted:
                watcher.forget()
                continue
            try:
                await watcher.look()
            except VpcError as error:   # that part of the app does not run here, or did not answer
                log.debug("%s: %s", watcher.kind, error.code)
            except Exception:
                log.exception("the watcher for %s failed", watcher.kind)

    async def tell(self, kind: str, text: str, view: str = "", tag: str = "", silent: bool = False) -> bool:
        """False: vpc-root is not there, so nobody was told. Everything else counts as told: rather once too few than
        twice."""
        try:
            await self.app.ctx.root.notice(kind, text[:300], view, tag[:60], silent)
        except VpcError as error:
            log.warning("a notification was not handed over (%s)", error.code)
            return error.code != "failed"
        return True
