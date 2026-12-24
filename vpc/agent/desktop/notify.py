"""Notifications of the desktop: sending one to it, and reading what it shows. The monitor runs only while he forwards
them to the chat or a phone wants them (contracts 19.6), and not otherwise."""
import asyncio
import json
import logging
import weakref

from ...common.protocol import APP_NAME
from .. import env as programs
from ..context import VpcError

log = logging.getLogger("vpc.agent")
LOOK = 30                                       # seconds between two questions whether a phone wants them
_MONITOR = ["busctl", "--user", "monitor", "--json=short",
            "--match", "type='method_call',interface='org.freedesktop.Notifications',member='Notify'",
            "--match", "type='method_call',interface='org.gtk.Notifications',member='AddNotification'"]
_watchers: weakref.WeakKeyDictionary = weakref.WeakKeyDictionary()


def read_line(line: bytes) -> tuple[str, str, str] | None:
    """(app, title, body) of one line of the monitor; None for anything else, and for the copy that GNOME sends to its
    own shell (`x-shell-sender-pid`), which would show everything twice."""
    try:
        message = json.loads(line)
        data = message["payload"]["data"]
        if message.get("member") == "Notify":
            app, _, _, title, body, _, hints, _ = data
            if "x-shell-sender-pid" in hints:
                return None
        elif message.get("member") == "AddNotification":
            app, _, about = data
            title, body = (about.get(name, {}).get("data", "") for name in ("title", "body"))
        else:
            return None
        if app == APP_NAME:                     # what he sent to the PC himself
            return None
        return str(app)[:100], str(title)[:200], str(body)[:1000]
    except (ValueError, KeyError, TypeError, AttributeError, RecursionError):
        return None


class Watcher:
    def __init__(self, app):
        self.app, self.poke = app, asyncio.Event()
        self.proc = None
        self.task = app.spawn(self._run())

    async def _wanted(self) -> bool:
        if self.app.off:
            return False
        if self.app.ctx.prefs.get("notify.forward"):
            return True
        try:
            return "forward" in (await self.app.ctx.root.read("push"))["wanted"]
        except (VpcError, KeyError, TypeError):
            return False                        # an error means no

    async def _run(self) -> None:
        while True:
            try:
                await self._turn()
            except Exception:
                log.exception("the notifications cannot be watched")
            await self.app.clock.wait(self.poke, LOOK)
            self.poke.clear()

    async def _turn(self) -> None:
        running = self.proc is not None and self.proc.returncode is None
        wanted = await self._wanted()
        if wanted and not running:
            self.proc = await programs.start(_MONITOR, await self.app.ctx.env(), stdin=asyncio.subprocess.DEVNULL,
                                             stdout=asyncio.subprocess.PIPE, stderr=asyncio.subprocess.DEVNULL,
                                             limit=1 << 20)
            self.app.spawn(self._read(self.proc))
        elif not wanted and running:
            await self.stop()

    async def _read(self, proc) -> None:
        while True:
            try:
                line = await proc.stdout.readline()
            except ValueError:                  # longer than the limit: not a notification that we show
                continue
            if not line:
                return
            found = read_line(line)
            if found:
                try:
                    await self.app.ctx.root.forward(*found, chat=bool(self.app.ctx.prefs.get("notify.forward")))
                except VpcError as error:
                    log.warning("a notification was not forwarded (%s)", error.code)

    async def stop(self) -> None:
        proc, self.proc = self.proc, None
        if proc is not None:
            await programs.end(proc)

    async def end(self) -> None:
        self.task.cancel()
        await self.stop()


async def setup(app) -> None:
    _watchers[app] = Watcher(app)


async def teardown(app) -> None:
    watcher = _watchers.pop(app, None)
    if watcher:
        await watcher.end()


async def send(ctx, args: dict) -> None:
    rc, _, err = await ctx.run(["notify-send", "-a", APP_NAME, "--", args["title"], args["text"]], env=await ctx.env(),
                               timeout=10)
    if rc != 0:
        raise VpcError("failed", err.strip()[:200] or f"Nobody is logged in at {ctx.pc}.")


async def forward(ctx, args: dict) -> None:
    if ctx.app.shared:
        raise VpcError("refused", f"Colleagues use {ctx.pc}, whose messages would go with yours.")
    ctx.prefs["notify.forward"] = args["on"]
    watcher = _watchers.get(ctx.app)
    if watcher:
        watcher.poke.set()
