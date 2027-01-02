"""The topic `displays`: the monitors, Night light and Do not disturb, and for the open page of a panel `settings_rev`,
a mark that moves when a value of that page does; the page then asks for its rows (core's `SettingRows`). Nothing is
asked again and again: `follow.py` says which key or service moved, and only the rows that it feeds are read."""
import hashlib
import json
import logging
import time

from ..areas.settings import READERS, rows_of
from ..areas.settings_rows import ROWS
from . import custom, displays, follow, gs, read
from .dynamic import FOR_PANEL
from .row import Row, key

log = logging.getLogger("vpc.agent")
AGAIN = 300                             # seconds: the slow look below the signals, for what nobody says
SOON = 10                               # seconds: the look after a reading that failed, then twice as long each time
SETTLE, MOST = 0.3, 2                   # a burst is one message: read when it has been quiet, at the latest after MOST
NIGHT, DND = key("co:night-light-enabled"), key("nt:show-banners")
PROGRAMS = key("nt:application-children")       # a program that sent its first notification gets rows of its own
PANELS = {row.panel for row in ROWS} | set(FOR_PANEL)
# which readers a source of helpers/watch.py feeds
FED = {"monitors": ("screens",), "extensions": ("extension",), "night": ("night_pause",), "power": ("power_mode",),
       "units": ("suspend", "sharing", "ssh", "ntp"), "accounts": ("formats", "language", "autologin"),
       "online": ("accounts",), "host": ("hostname",), "timedate": ("ntp", "time", "timezone"),
       "network": ("connectivity",), "report": ("report",), "colour": ("carried",), "files": ("default_app",),
       "forward": ("forward",)}         # said by notify.py


async def _keys(ctx, env: dict, row: Row) -> set:
    """Every GSettings key that the row's value comes from."""
    found = set(row.keys)
    if row.via == "sharing" and row.arg != "rygel":
        found.add(key(f"{row.arg}:enable"))
    if row.via == "custom":                     # and the three keys of each entry that the list names
        listed, = await gs.batch(ctx, [gs.op("read", row.keys[0])], env)
        found |= {(custom.SCHEMA, name, path) for path in listed.get("value") or [] for name in custom.FIELDS}
    return found


class Page:
    def __init__(self, ctx, listener: follow.Listener, panel: str | None):
        self.ctx, self.listener = ctx, listener
        self.panel = panel if panel in PANELS else None
        self.monitors = panel in (None, "displays")
        self.viewer = follow.Viewer()
        self.rows: list[Row] = []
        self.keys: dict = {}                    # id -> the keys of the row
        self.now: dict = {}                     # id -> the row as it was last read
        self.seen, self.moves = "", 0           # the two halves of the mark
        self.screen: dict = {}
        self.switches: dict = {}

    async def begin(self) -> None:
        env = await self.ctx.env()
        if self.ctx.unlocked and self.panel:
            self.rows = await rows_of(self.ctx, env, self.panel)
        await self._watch(env)
        await self._screen(env)
        if self.ctx.unlocked:                   # settings need the unlock; the monitors do not
            await self._switches(env)
            self.now = await self._read(env, self.rows)
            self.seen = hashlib.sha256(json.dumps(self.now, sort_keys=True).encode()).hexdigest()[:12]

    async def _watch(self, env: dict) -> None:
        self.keys = {row.id: await _keys(self.ctx, env, row) for row in self.rows}
        wanted = set().union(*self.keys.values(), {NIGHT, DND} if self.ctx.unlocked else set(),
                             {PROGRAMS} if self.panel == "notifications" else set())
        if wanted != self.viewer.keys or self.viewer not in self.listener.viewers:
            self.viewer.keys = wanted
            await self.listener.join(self.viewer)

    async def _screen(self, env: dict) -> None:
        if self.monitors:
            data = await displays.state(self.ctx, env)
            self.screen = displays.rows(data) if data else {"serial": None, "monitors": [], "layout_mode": 1}

    async def _switches(self, env: dict) -> None:
        night, dnd = await gs.batch(self.ctx, [gs.op("read", NIGHT), gs.op("read", DND)], env)
        self.switches = {"night": night.get("value"), "dnd": None if not dnd["ok"] else not dnd["value"]}

    async def _read(self, env: dict, rows: list) -> dict:
        return {one["id"]: one for one in await read.views(self.ctx, rows, READERS, env)}

    async def update(self, changed: set, sources: set, everything: bool) -> None:
        env = await self.ctx.env()
        if everything or "monitors" in sources:
            await self._screen(env)
        if not self.ctx.unlocked:
            return
        if everything or changed & {NIGHT, DND}:
            await self._switches(env)
        if not self.panel:
            return
        before, new = dict(self.now), set()
        if everything or "colour" in sources or PROGRAMS in changed:    # there may be other rows now
            known = {row.id for row in self.rows}
            self.rows = await rows_of(self.ctx, env, self.panel)
            new = {row.id for row in self.rows} - known
            await self._watch(env)
            self.now = {row.id: self.now[row.id] for row in self.rows if row.id in self.now}
        fed = {via for source in sources for via in FED.get(source, ())}
        hit = [row for row in self.rows if everything or row.id in new or row.via in fed or self.keys[row.id] & changed]
        if any(row.via == "custom" for row in hit):
            await self._watch(env)
        self.now |= await self._read(env, hit) if hit else {}
        # A key that moved counts also when it is back where it was: the page may have read it in between.
        if self.now != before or any(self.keys[row.id] & changed for row in hit):
            self.moves += 1

    def out(self) -> dict:
        out = dict(self.screen)
        if self.ctx.unlocked:
            out |= self.switches
            out["settings_rev"] = f"{self.seen}.{self.moves}" if self.panel else None
        return out


async def _settle(viewer: follow.Viewer) -> None:
    end = time.monotonic() + MOST
    while time.monotonic() < end:
        viewer.wake.clear()                     # what it brought stays until it is taken
        if not await follow.within(viewer.wake, SETTLE):
            return


async def watch(ctx, args: dict, emit) -> None:
    listener = follow.of(ctx.app)
    page = Page(ctx, listener, args.get("panel"))
    try:
        await page.begin()
        told = page.out()
        await emit(told)
        look, pause = time.monotonic() + AGAIN, SOON
        while True:
            if await follow.within(page.viewer.wake, max(look - time.monotonic(), 0)):
                await _settle(page.viewer)
            changed, sources, everything = page.viewer.take()
            if time.monotonic() >= look:
                everything, look = True, time.monotonic() + AGAIN
            try:
                await page.update(changed, sources, everything)
            except Exception:                   # what moved is taken already, so all of it is read again soon
                log.warning("what changed cannot be read just now", exc_info=True)
                look, pause = min(look, time.monotonic() + pause), min(pause * 2, AGAIN)
                continue
            pause = SOON
            out = page.out()
            if out != told:
                told = out
                await emit(out)
    finally:
        listener.leave(page.viewer)
