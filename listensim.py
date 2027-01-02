"""The real `listener.py` in simulated time: many PCs, one Telegram (the rules of `faketelegram.py`, without the wire), lines that fail, PCs that
crash, another program with the token. A world records what became of each request; `test_listen_sim.py` judges it. No tests in here.
"""
from __future__ import annotations

import asyncio
import collections
import random
import re
from types import SimpleNamespace

import book as books
import faketelegram
import listen_tell
import listener
import views
from fakehttp import Refuse
from listensim_line import App, Bot, Loop, Reader, now
from pcs_list import Entry, Pcs

EPOCH = 1_800_000_000
NAMES = ["girni", "mercy", "studio", "server", "laptop"]
ROW = collections.namedtuple("Row", "id target kind at")


class PC:
    def __init__(self, world, name, rank):
        self.world, self.name, self.up, self.net, self.task = world, name, False, True, None
        self.entry = Entry(f"{rank:08x}", name, "", "linux", 0, False, False)
        self.book = books.Book(":memory:", clock=lambda: EPOCH + now())
        self.turns = []                 # when it began to listen
        told = self.book.told
        self.book.told = lambda ident: (world.told.add(ident), told(ident))[1]

    def start(self) -> None:
        app = App(self.world, self)
        self.wake = asyncio.Event()
        pcs = Pcs(self.entry, book=self.book, clock=now)
        hooks = {"tell": self.tell, "claims": self.claims, "linked": self.linked} if self.world.link else {}
        self.listener = listener.Listener(app, pcs, book=self.book, wake=self.wake, on_listen=self.on_listen, left=lambda _app: None,
                                          absent=self.absent, clock=now, **hooks)
        self.up, self.task = True, asyncio.ensure_future(self.listener.serve(asyncio.Event()))

    def crash(self) -> None:
        self.up = False
        self.world.cut.update(row[0] for row in self.book._rows("begun"))     # a look that is cut off is not told (26.3)
        mine = self.listener
        for task in [*mine.running, *mine.beside, mine.telling, mine.pcs.again, self.task]:
            if task:
                task.cancel()

    async def on_listen(self, _app, started):
        if started:
            self.turns.append(now())

    async def absent(self, _app, update, entry):
        self.world.refused[update.update_id].append((now(), self.name, "absent"))

    def reached(self) -> list:
        return [p for p in self.world.pcs if p is not self and p.up and p.net and self.net]

    async def tell(self, entry, _ident, _panel) -> bool:
        for other in self.reached():
            if other.name == entry.name:
                await asyncio.sleep(.15)
                other.wake.set()
                return True
        return False

    async def claims(self) -> list:
        return [p.listener.pcs.me.listened for p in self.reached()]

    async def linked(self) -> bool:
        return bool(self.reached())


class World:
    def __init__(self, count: int, link: bool = False):
        self.tg, self.link = faketelegram.FakeTelegram(), link
        self.tg.started.add(1)
        self.pcs = [PC(self, name, rank) for rank, name in enumerate(NAMES[:count])]
        self.sent: list[ROW] = []
        self.done, self.refused = collections.defaultdict(list), collections.defaultdict(list)
        self.told, self.cut, self.stolen, self.able, self.back = set(), set(), set(), [], []

    def request(self, setup: bool = False) -> None:
        n, chance, target = len(self.sent), random.random(), random.choice(self.pcs).name
        tag = views.tag(target)
        if setup and chance < .01:
            self.sent.append(ROW(self.tg.say(f"/start setup-{n}"), None, "setup", now()))
        elif chance < .3:
            self.sent.append(ROW(self.tg.tap(f"x:{tag}:{n}"), target, "tap", now()))
        elif chance < .55:
            self.sent.append(ROW(self.tg.tap(f"y:{tag}:{n}:m"), target, "tap", now()))
        elif chance < .65:
            self.sent.append(ROW(self.tg.tap(f"xf:{tag}:{n}"), None, "tap", now()))
        else:
            self.sent.append(ROW(self.tg.say(f"w{n}"), None, "word", now()))

    async def trouble(self) -> None:
        while True:
            await asyncio.sleep(random.expovariate(1 / 90))
            pc = random.choice(self.pcs)
            if random.random() < .5 and pc.up:
                pc.crash()
                await asyncio.sleep(random.choice([1, 5, 40, 200]))
                pc.start()
            elif pc.up:
                pc.net = False
                await asyncio.sleep(random.choice([1, 8, 30, 120]))
                pc.net = True

    async def nights(self) -> None:
        """All PCs off for ten minutes, again and again."""
        while True:
            await asyncio.sleep(1500)
            start = now()
            for pc in self.pcs:
                pc.crash()
            await asyncio.sleep(600)
            for pc in self.pcs:
                pc.start()
            self.back.append((start, now()))

    async def thief(self, lasts: float, after: float = 300) -> None:
        """Another program with the same token."""
        await asyncio.sleep(after)
        offset, end = 0, now() + lasts
        while now() < end:
            try:
                for update in await self.tg.answer(Bot.token, "getupdates", {"offset": offset, "timeout": 50}, Reader()):
                    offset = update["update_id"] + 1
                    self.stolen.add(update["update_id"])
            except Refuse:
                await asyncio.sleep(3)

    async def watch(self) -> None:
        while True:
            self.able.append(any(p.up and p.net for p in self.pcs))
            await asyncio.sleep(1)

    async def play(self, requests: int, *, rough: bool = False, nights: bool = False, thief: float = 0, setup: bool = False) -> None:
        noise = [asyncio.ensure_future(self.watch())]
        for pc in self.pcs:
            asyncio.get_running_loop().call_later(random.uniform(0, 5), pc.start)
        await asyncio.sleep(30)
        noise += [asyncio.ensure_future(self.trouble()) for _ in range(2 * rough)]
        noise += [asyncio.ensure_future(self.nights())] if nights else []
        noise += [asyncio.ensure_future(self.thief(thief))] if thief else []
        while len(self.sent) < requests:
            await asyncio.sleep(random.expovariate(1 / 12))
            self.request(setup)
            if random.random() < .1:            # a double tap: two requests (what it may do, the mark decides: 26.4)
                self.request(setup)
        for job in noise[1:]:
            job.cancel()
        for pc in self.pcs:
            pc.net = True
            if not pc.up:
                pc.start()
        await asyncio.sleep(900)
        noise[0].cancel()
        for pc in self.pcs:
            pc.crash()
        await asyncio.sleep(10)

    # --- what became of the requests ---

    def nobody_could(self, row: ROW) -> bool:
        """A tap that Telegram dropped after 150 s without a PC that was on for a minute of them."""
        stretch = best = 0
        for able in self.able[int(row.at):int(row.at) + faketelegram.TAP]:
            stretch = stretch + 1 if able else 0
            best = max(best, stretch)
        return row.kind == "tap" and best < 60

    def judge(self) -> SimpleNamespace:
        named = set(re.findall(r"“(w\d+)”", " ".join(self.tg.texts())))
        wrong, gone, waits, twice, both = [], [], [], 0, 0
        for n, row in enumerate(self.sent):
            done, refused = self.done.get(row.id, []), self.refused.get(row.id, [])
            absent = [r for r in refused if r[2] == "absent"]
            if row.target and (len(done) > 1 or any(pc != row.target for _, pc in done)):
                wrong.append((row, done, refused))
            twice += not row.target and len(done) > 1
            both += len(absent) > 1 or bool(done and absent)      # two pages for one tap: nothing is done twice (26.2, rule 1)
            first = [t for t, _ in done] + [r[0] for r in refused]
            if first and row.kind != "setup":
                sent = max([row.at, *(back for start, back in self.back if start <= row.at < back)])
                waits.append(max(0.0, min(first) - sent))       # sent while all were off: from the moment they are on again
            elif not (first or row.id in self.told or row.id in self.cut or row.id in self.stolen or f"w{n}" in named
                      or self.nobody_could(row)):
                gone.append(row)
        waits.sort()
        return SimpleNamespace(wrong=wrong, gone=gone, twice=twice, both=both, waits=waits, most=waits[int(len(waits) * .95)], longest=waits[-1],
                               refused=sum(r[2] == "absent" for rows in self.refused.values() for r in rows),
                               foreign=any("Another program uses the bot" in t for t in self.tg.texts()),
                               counted=max(len(p.listener.foreign) for p in self.pcs))       # 409s that one PC took for a stranger's


def simulate(monkeypatch, seed: int, count: int, requests: int, link: bool = False, **how) -> SimpleNamespace:
    """One world from start to end; a fixed seed gives the same world again."""
    async def play(world):
        await world.play(requests, **how)
        return world.judge()

    return in_world(monkeypatch, seed, count, play, link)


def in_world(monkeypatch, seed: int, count: int, scenario, link: bool = False):
    """`await scenario(world)` in simulated time."""
    random.seed(seed)
    loop = Loop()
    clock = SimpleNamespace(monotonic=loop.time, time=lambda: EPOCH + loop.time())
    monkeypatch.setattr(faketelegram, "time", clock)

    async def date(bot):
        return EPOCH + loop.time() if bot.pc.net else None

    monkeypatch.setattr(listen_tell, "server_date", date)

    async def run():
        world = World(count, link)
        try:
            return await scenario(world)
        finally:
            for pc in world.pcs:            # nothing of one world runs on into the next
                if pc.task:
                    pc.crash()
            await asyncio.sleep(10)

    try:
        return loop.run_until_complete(run())
    finally:
        loop.close()
