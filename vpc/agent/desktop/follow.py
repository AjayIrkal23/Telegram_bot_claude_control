"""One listener for all open pages: `helpers/watch.py`, which starts with the first viewer and ends with the last. When
it ends by itself (killed, or the session's bus went away) it is started again, and every viewer reads anew."""
import asyncio
import json
import logging

from .. import env as programs
from ..context import VpcError
from . import gs

log = logging.getLogger("vpc.agent")
HELPER = gs.HELPERS / "watch.py"
ACK = 5                                 # seconds that the helper may take to say that it watches
WAITS = (1, 2, 5, 10, 30)               # seconds before it is started again, longer each time that it falls at once
_listeners: dict = {}                   # app -> its Listener, for good: a page may hold it before it joins


async def within(event: asyncio.Event, seconds: float) -> bool:
    """Whether the event came in time. Not `wait_for`: on Python 3.10 it swallows the cancel of a page that closes just
    as the event comes."""
    waiter = asyncio.ensure_future(event.wait())
    try:
        done, _ = await asyncio.wait({waiter}, timeout=seconds)
        return bool(done)
    finally:
        waiter.cancel()


class Viewer:
    """What one open page waits for: the keys it shows, and what has moved since it last looked."""

    def __init__(self):
        self.keys: set = set()                  # (schema, key, path)
        self.changed: set = set()
        self.sources: set = set()
        self.everything = False                 # the listener was away: nobody knows what it missed
        self.wake = asyncio.Event()

    def tell(self, key: tuple | None = None, source: str | None = None, everything: bool = False) -> None:
        if key:
            self.changed.add(key)
        if source:
            self.sources.add(source)
        self.everything |= everything
        self.wake.set()

    def take(self) -> tuple[set, set, bool]:
        found = self.changed, self.sources, self.everything
        self.changed, self.sources, self.everything = set(), set(), False
        self.wake.clear()
        return found


class Listener:
    def __init__(self, app):
        self.app = app
        self.viewers: set[Viewer] = set()
        self.proc = None
        self.task: asyncio.Task | None = None
        self.seq = 0
        self.asked: dict[int, asyncio.Event] = {}
        self.ready = asyncio.Event()            # there is a helper to write to

    async def join(self, viewer: Viewer) -> None:
        """Also for other keys of the same viewer. Returns when they are watched, so that nothing can change unseen
        between that and the reading that follows."""
        self.viewers.add(viewer)
        if self.task is None or self.task.done():
            self.ready.clear()
            self.task = self.app.spawn(self._run())
        await self.watch()

    def leave(self, viewer: Viewer) -> None:
        """Without waiting: the stream that calls it may be on its way out."""
        self.viewers.discard(viewer)
        if not self.viewers:
            self.end()

    def end(self) -> None:
        task, proc, self.task, self.proc = self.task, self.proc, None, None
        if task is not None:
            task.cancel()
        if proc is not None:
            self.app.spawn(programs.end(proc))

    async def watch(self) -> None:
        """Sends the keys of all viewers and waits for the helper's word. A helper that does not answer costs only the
        speed: the slow look still finds what changed."""
        if await within(self.ready, ACK):
            seq = self._send()
            try:
                if await within(self.asked[seq], ACK):
                    return
            finally:
                self.asked.pop(seq, None)
        log.warning("the watcher of settings does not answer")

    def _send(self) -> int:
        self.seq += 1
        self.asked[self.seq] = asyncio.Event()
        keys = sorted({one for viewer in self.viewers for one in viewer.keys}, key=str)
        if self.proc is not None and self.proc.returncode is None:
            self.proc.stdin.write(json.dumps({"seq": self.seq, "keys": keys}).encode() + b"\n")
        return self.seq

    def heard(self, message: dict) -> None:
        if "watching" in message:
            event = self.asked.get(message["watching"])
            if event:
                event.set()
        elif "changed" in message:
            key = tuple(message["changed"])
            for viewer in self.viewers:
                if key in viewer.keys:
                    viewer.tell(key=key)
        elif "from" in message:
            for viewer in self.viewers:
                viewer.tell(source=message["from"])

    async def _again(self) -> None:
        """A new helper: say what to watch, and only then let everybody read what may have been missed."""
        await self.watch()
        for viewer in self.viewers:
            viewer.tell(everything=True)

    async def _run(self) -> None:
        falls, again = 0, False
        while True:
            try:
                env = await self.app.ctx.env()
                proc = self.proc = await programs.start(
                    [*gs.PYTHON, str(HELPER)], env, stdin=asyncio.subprocess.PIPE, stdout=asyncio.subprocess.PIPE,
                    stderr=asyncio.subprocess.DEVNULL, limit=1 << 20)
                self.ready.set()
                if again:
                    self.app.spawn(self._again())
                while line := await proc.stdout.readline():
                    self.heard(json.loads(line))
                    falls = 0                   # it works: the next fall waits the shortest again
                await proc.wait()
            except (VpcError, OSError, ValueError):
                log.exception("the watcher of settings fell")
                if self.proc is not None:               # one that talks nonsense still runs
                    await programs.end(self.proc)
            self.ready.clear()
            await asyncio.sleep(WAITS[min(falls, len(WAITS) - 1)])
            falls, again = falls + 1, True


def of(app) -> Listener:
    if app not in _listeners:
        _listeners[app] = Listener(app)
    return _listeners[app]


def end(app) -> None:
    if app in _listeners:
        _listeners[app].end()
