"""`speed.run`, `speed.history` and the topic `speed`. One test per PC at a time, never while its screen is watched; a
test goes on to its end when the browser that started it is gone. The last 30 results lie in speed.json."""
import asyncio
import json
import logging
import os
import re
import time

from .. import env as programs
from ..config import read_json, write_json
from ..context import VpcError
from . import commands, counters, reach, speed

log = logging.getLogger("vpc.agent")
KEEP = 30
PING_HOST = "1.1.1.1"
IDLE = {"phase": "idle", "mbps": 0.0, "bytes": 0}


async def link(ctx) -> tuple[str | None, str | None]:
    """(port, what it is) of the way out: the speed of the radio or the cable limits what a test can show."""
    try:
        routes = json.loads(await commands.maybe(ctx, ["ip", "-j", "route", "show", "default"]) or "[]")
        iface = routes[0]["dev"]
    except (ValueError, IndexError, KeyError, TypeError):
        return None, None
    if iface in counters.wireless():
        text = await commands.maybe(ctx, ["iw", "dev", iface, "link"])
        freq = re.search(r"^\s*freq: (\d+)", text, re.M)
        rate = re.search(r"^\s*tx bitrate: ([\d.]+)", text, re.M)
        band = "" if not freq else f" {'2.4' if int(freq[1]) < 3000 else '5' if int(freq[1]) < 5925 else '6'} GHz"
        return iface, f"Wi-Fi{band}" + (f", {float(rate[1]):g} Mbit/s" if rate else "")
    speed_of = counters.speed_mbps(iface)
    kind = "Cable" if iface in counters.hardware() else iface            # a VPN's tunnel is named by itself
    return iface, f"{kind} {speed_of} Mbit/s" if speed_of else kind


class SpeedTest:
    def __init__(self):
        self.state, self.number, self.waiting, self.running = dict(IDLE), 0, set(), False

    def report(self, phase: str, mbps: float, size: int, result: dict | None = None) -> None:
        self.state = {"phase": phase, "mbps": round(mbps, 1), "bytes": size} | ({"result": result} if result else {})
        self.number += 1
        for one in self.waiting:
            if not one.done():
                one.set_result(None)
        self.waiting.clear()

    async def watch(self, ctx, args: dict, emit) -> None:
        """The topic: its state at once, then every change."""
        while True:
            seen = self.number
            await emit(self.state)
            while self.number == seen:
                one = asyncio.get_running_loop().create_future()
                self.waiting.add(one)
                try:
                    await one
                finally:
                    self.waiting.discard(one)       # also when the browser has left

    async def run(self, ctx, args: dict) -> dict:
        if self.running:
            raise VpcError("busy", "A speed test is running already.")
        if ctx.active("screen"):
            raise VpcError("busy", "The screen is being watched, and that uses the same line.")
        self.running = True
        return await asyncio.shield(ctx.app.spawn(self._run(ctx)))

    async def _run(self, ctx) -> dict:
        try:
            iface, what = await link(ctx)
            found = await speed.run(self.report, lambda: self._lost(ctx),
                                    used=lambda: counters.counters([iface]).get(iface) if iface else None)
            result = {"time": int(time.time()), "iface": iface, "link": what, **found}
            try:
                await programs.in_thread(self._keep, ctx, result)
            except OSError:                 # a full disk: the figures were paid for and are still shown
                log.exception("the result of the speed test could not be kept")
        except BaseException:
            self.report("idle", 0, 0)
            raise
        finally:
            self.running = False
        self.report("done", result["down_mbps"], result["bytes_down"] + result["bytes_up"], result)
        return result

    @staticmethod
    async def _lost(ctx) -> float | None:
        """None also when nothing came back at all while the server answers: then pings are blocked, not lost."""
        try:
            found = await reach.pinged(ctx, PING_HOST, 20)
        except VpcError:
            return None
        return found["loss_pct"] if found["received"] else None

    # history

    @staticmethod
    def _file(ctx) -> str:
        return os.path.join(ctx.app.state_dir, "speed.json")

    def _rows(self, ctx) -> list:
        found = read_json(self._file(ctx), [])
        return found if isinstance(found, list) else []

    def _keep(self, ctx, result: dict) -> None:
        write_json(self._file(ctx), [result, *self._rows(ctx)][:KEEP])

    async def history(self, ctx, args: dict) -> dict:
        return {"rows": await programs.in_thread(self._rows, ctx)}


TEST = SpeedTest()
