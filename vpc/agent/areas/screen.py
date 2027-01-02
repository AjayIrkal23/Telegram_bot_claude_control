"""The live screen (contracts 14): the monitors of this PC, and one child for each monitor that somebody watches. The
child (`vpc/screen/main.py`) makes the picture and obeys the app; this area starts it, passes on what both say, and
ends it. What this area alone knows is Face Guard: while it is locked, the child gets `hold`."""
import asyncio
import json
import logging
import struct
import weakref
from pathlib import Path

import httpx
from aiohttp import WSMsgType

import face_guard

from ...screen.capture import Capture
from ...screen.monitors import from_mutter, from_xrandr
from .. import env as programs
from ..context import Stream, VpcError

log = logging.getLogger("vpc.agent")
PROGRAM = Path(__file__).resolve().parents[2] / "screen" / "main.py"
PYTHON = ["/usr/bin/python3", "-I", "-B"]       # the only one that has `gi`
MOST = 4                                        # children on one PC
LOOK = 2                                        # seconds between two looks at the monitors and at Face Guard
LARGEST = 32 * 1024 * 1024                      # bytes of one message of the child
DISPLAYS = ("org.gnome.Mutter.DisplayConfig", "/org/gnome/Mutter/DisplayConfig", "org.gnome.Mutter.DisplayConfig")
PASSED = ("monitor", "codecs", "maxw", "fps", "kbit", "audio", "rtc")   # of `screen.open` to the child
APP, VIDEO, AUDIO, AGENT = 0, 1, 2, 3           # types of the child's output

_children: weakref.WeakKeyDictionary = weakref.WeakKeyDictionary()      # app -> the children that run
_capture: weakref.WeakKeyDictionary = weakref.WeakKeyDictionary()       # app -> who holds mouse and keyboard
_direct: weakref.WeakKeyDictionary = weakref.WeakKeyDictionary()        # app -> does this PC have the direct path?


# ---- what this PC has

async def _state(ctx, env: dict):
    rc, out, _ = await ctx.run(["busctl", "--user", "--json=short", "call", *DISPLAYS, "GetCurrentState"], timeout=5,
                               env=env)
    return json.loads(out)["data"] if rc == 0 else None


def _x11(env: dict) -> bool:
    return (env.get("XDG_SESSION_TYPE") or ("wayland" if env.get("WAYLAND_DISPLAY") else "x11")) == "x11"


async def _backend(ctx, env: dict) -> str | None:
    """By the kind of session: `mutter` for GNOME on Wayland, `x11` for an X server."""
    if _x11(env):
        return "x11" if env.get("DISPLAY") else None
    return "mutter" if await _state(ctx, env) else None


async def monitors(ctx) -> list[dict]:
    """The rows of the topic, from left to right. None at all when nobody is logged in."""
    env = await ctx.env()
    state = await _state(ctx, env)
    rows = from_mutter(state) if state else []
    if _x11(env) and env.get("DISPLAY"):
        rc, out, _ = await ctx.run(["xrandr", "--listmonitors"], timeout=5, env=env)
        names = {row["id"]: row["name"] for row in rows}
        rows = [row | {"name": names.get(row["id"], row["name"])} for row in from_xrandr(out)] if rc == 0 else []
    return rows


async def _watch_monitors(ctx, args, emit):
    told = None
    while True:
        try:
            rows = await monitors(ctx)
        except (VpcError, ValueError):          # a desktop too busy to answer: what was told last still holds
            if told is None:
                raise                           # an error ends a topic, so only when there is nothing to show
        else:
            if rows != told:
                told = rows
                await emit({"rows": rows})
        await asyncio.sleep(LOOK)


async def _ask_direct() -> bool:
    try:
        rc, out, _ = await programs.run([*PYTHON, str(PROGRAM), "--rtc"], timeout=20)
    except VpcError:
        return False
    return rc == 0 and out.strip() == "yes"


async def setup(app) -> None:
    """Loading GStreamer takes a while, so it is asked before the first login and not during it."""
    _direct[app] = app.spawn(_ask_direct())
    _capture[app] = Capture()
    app.spawn(_capture[app].watch(app.ctx.env))


async def caps(ctx) -> dict:
    backend, asked = await _backend(ctx, await ctx.env()), _direct.get(ctx.app)
    if asked:
        await asyncio.wait({asked}, timeout=2)
    return {"mutter": backend == "mutter", "x11": backend == "x11",
            "rtc": bool(asked and asked.done() and not asked.cancelled() and asked.result())}


# ---- one viewer

def _nobody(ctx) -> VpcError:
    return VpcError("not_supported", f"Nobody is logged in at {ctx.pc}, so there is no desktop.")


async def open_screen(ctx, args) -> dict:
    if len(_children.get(ctx.app, ())) >= MOST:
        raise VpcError("busy", f"{MOST} screens are open already. Close one first.")
    rows = await monitors(ctx)
    if not rows:
        raise _nobody(ctx)
    if args["monitor"] not in {row["id"] for row in rows}:
        raise VpcError("not_found", "This monitor is not connected any more.")
    return {"ticket": ctx.ticket("screen", args)}


async def _guard_locked(before: bool) -> bool:
    """Whether Face Guard holds this PC. Where none runs, nothing does; when it does not answer, all stays as it was."""
    try:
        return (await face_guard.call("GET", "/api/status")).get("state") == "locked"
    except face_guard.Unreachable as error:
        return False if not face_guard.URL or isinstance(error.__cause__, httpx.ConnectError) else before


class Child:
    def __init__(self, ctx, ws, proc, hold: bool, monitor: str):
        self.ctx, self.ws, self.proc, self.hold, self.monitor = ctx, ws, proc, hold, monitor
        self.said_closed = False
        self.ending: asyncio.Task | None = None

    async def end(self) -> None:
        """SIGTERM, on which it lets go of every key, and SIGKILL after 2 s. Once, and to its end, whoever asks."""
        if self.ending is None:
            self.ending = self.ctx.app.spawn(programs.end(self.proc))
        await asyncio.shield(self.ending)

    async def tell(self, message: dict) -> None:
        # not escaped: that would double a paste in another script, past the longest line that the child takes
        line = json.dumps(message, separators=(",", ":"), ensure_ascii=False).encode(errors="replace") + b"\n"
        try:
            self.proc.stdin.write(line)
            await self.proc.stdin.drain()
        except (ConnectionError, RuntimeError):         # it has ended; `listen` notices that too
            pass

    async def listen(self) -> None:
        """From the child to the app, until it ends. A slow browser slows this down and with it the child."""
        out = self.proc.stdout
        try:
            while True:
                size, kind = struct.unpack(">IB", await out.readexactly(5))
                if size > LARGEST:
                    raise VpcError("failed", "The screen program has sent something odd.")
                data = await out.readexactly(size)
                if kind in (VIDEO, AUDIO):
                    await self.ws.send_bytes(data)
                elif kind == APP:
                    self.said_closed |= size < 200 and json.loads(data).get("t") == "closed"
                    await self.ws.send_str(data.decode())
                elif kind == AGENT:
                    self._reported(json.loads(data))
        except asyncio.IncompleteReadError:
            pass

    def _reported(self, message: dict) -> None:
        if message.get("t") in ("pause", "resume"):
            self.ctx.paused(message["t"] == "pause")
        elif message.get("t") == "audio" and message.get("on"):
            self.ctx.app.spawn(self.ctx.root.log("listen", {"monitor": self.monitor}))
        elif message.get("t") == "freed":
            _capture[self.ctx.app].freed()

    async def forward(self) -> None:
        """From the app to the child, until the browser is gone."""
        async for message in self.ws:
            if message.type != WSMsgType.TEXT:
                continue
            try:
                found = json.loads(message.data)
            except (ValueError, RecursionError):
                continue
            if isinstance(found, dict) and found.get("t") != "hold":        # only we may say that
                await self.tell(found)

    async def guard(self) -> None:
        while True:
            await asyncio.sleep(LOOK)
            hold = await _guard_locked(self.hold)
            if hold != self.hold:
                self.hold = hold
                await self.tell({"t": "hold", "on": hold})


async def serve(ctx, ws, params) -> None:
    app = ctx.app
    children = _children.setdefault(app, set())
    if len(children) >= MOST:
        raise VpcError("busy", f"{MOST} screens are open already. Close one first.")
    place = object()                            # taken before the first wait, so that five at once do not all get in
    children.add(place)
    child = None
    try:
        env, hold = await ctx.env(), await _guard_locked(True)
        backend = await _backend(ctx, env)
        if backend is None:
            raise _nobody(ctx)
        proc = await programs.start(ctx.config.get("screen_cmd") or [*PYTHON, str(PROGRAM)],
                                    env | {"NO_AT_BRIDGE": "1", "CUDA_DEVICE_ORDER": "PCI_BUS_ID"},
                                    stdin=asyncio.subprocess.PIPE, stdout=asyncio.subprocess.PIPE, limit=1 << 20)
        child = Child(ctx, ws, proc, hold, params["monitor"])
        app.spawn(ctx.root.log("screen_open", {"monitor": child.monitor}))
        await child.tell({"backend": backend, "hold": hold, "view_only": bool(ctx.switches.get("screen_view_first")),
                          "notice": bool(ctx.switches.get("screen_notice")), "captured": _capture[app].state,
                          **{name: params[name] for name in PASSED}})
        await _until_the_first_ends(child.listen(), child.forward(), child.guard())
        if proc.stdout.at_eof() and not child.said_closed and child.ending is None:
            await ws.send_str(json.dumps({"t": "error", "code": "failed", "msg": "The picture has stopped."}))
            await ws.send_str(json.dumps({"t": "closed", "reason": "stopped"}))
    finally:
        children.discard(place)                 # no await before this and the next lines: we may be cancelled in here
        if child:
            app.spawn(ctx.root.log("screen_close", {"monitor": child.monitor}))
            await child.end()


async def _until_the_first_ends(*works) -> None:
    tasks = [asyncio.ensure_future(one) for one in works]
    try:
        done, _ = await asyncio.wait(tasks, return_when=asyncio.FIRST_COMPLETED)
        for one in done:
            one.result()
    finally:
        for one in tasks:
            one.cancel()


HANDLERS = {"screen.open": open_screen}
TOPICS = {"monitors": Stream(_watch_monitors)}
SOCKETS = {"screen": serve}
