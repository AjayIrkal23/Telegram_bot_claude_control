"""The rule of contracts 26 ("the chat is at one PC") in simulated time, against a Telegram that behaves as its own server's source says.

    python3 sim.py 60          60 worlds of each kind; ends with an error when a request was done twice or on another PC

Taps name a PC, texts name none. PCs crash and start again, lose their line, and lose the answer to a request that Telegram has carried out."""
import asyncio
import collections
import random
import sys


class Loop(asyncio.SelectorEventLoop):
    """Time jumps to the next event."""
    def __init__(self):
        super().__init__()
        self.t, real = 0.0, self._selector.select
        self._selector.select = lambda timeout=None: (setattr(self, "t", self.t + (timeout or 0)), real(0))[1]

    def time(self):
        return self.t


class Conflict(Exception):
    pass


class Lost(Exception):
    pass


def now():
    return asyncio.get_running_loop().time()


class Telegram:
    """Client.cpp of tdlib/telegram-bot-api 10.5: process_get_updates_query, do_get_updates, abort_long_poll, fail_query_conflict."""
    def __init__(self):
        self.queue, self.next, self.poll, self.quiet, self.before = [], 100, None, -9, (None, -9)

    def push(self, pc):
        update = {"id": self.next, "pc": pc, "at": now(), "end": now() + (150 if pc else 86400)}
        self.next += 1
        self.queue.append(update)
        if self.poll and not self.poll[0].done():
            (future, offset, limit), self.poll = self.poll, None
            future.set_result(self._take(offset, limit))
        return update

    def _take(self, offset, limit):
        self.queue = [u for u in self.queue if u["end"] >= now() and (offset <= 0 or u["id"] >= offset)]
        return [dict(u) for u in self.queue[:limit]]

    async def pending(self):
        return len(self._take(0, 1000))

    async def get(self, offset=0, timeout=0, limit=100):
        if self.before[0] == offset and timeout < 3 and now() < self.before[1] + 3:
            timeout = 3
        if self.before[0] == offset and now() < self.before[1] + .5:
            limit = 1
        self.before = (offset, now())
        if (found := self._take(offset, limit)) or not timeout:
            return found
        if self.poll and not self.poll[0].done():
            old, wait = self.poll[0], 0 if now() >= self.quiet else 3
            self.quiet = self.quiet if wait else now() + 3
            asyncio.get_running_loop().call_later(wait, lambda: old.done() or old.set_exception(Conflict()))
        future = asyncio.get_running_loop().create_future()
        self.poll = (future, offset, limit)
        try:
            return await asyncio.wait_for(asyncio.shield(future), timeout)
        except asyncio.TimeoutError:
            return []


LOOK, ABSENT, HOLD, GONE = 4, 10, 30, 10        # the numbers of contracts 26.2


class PC:
    def __init__(self, world, name, rank):
        self.world, self.name, self.rank = world, name, rank
        self.book, self.up, self.net, self.task, self.wake = {}, False, True, None, asyncio.Event()

    async def call(self, job):
        await asyncio.sleep(random.uniform(.05, .3))
        if not self.net:
            job.close()
            await asyncio.sleep(5)
            raise Lost
        answer = await job
        await asyncio.sleep(random.uniform(.05, .3))
        if not self.net:
            raise Lost                          # done there, and the answer never came
        return answer

    def start(self):
        self.up, self.task = True, asyncio.ensure_future(self.run())

    def crash(self):
        self.up = False
        self.task.cancel()

    async def run(self):
        self.hold, self.refused = 0, set()
        for number, state in self.book.items():
            if state == "begun":                # it stopped in the middle: said, never done again
                self.book[number] = "told"
                self.world.said[number].append(self.name)
        while True:
            try:
                await self.stand_by()
                await self.listen()
            except Lost:
                await asyncio.sleep(2)

    async def stand_by(self):
        since = None
        while True:
            try:
                await asyncio.wait_for(self.wake.wait(), LOOK * random.uniform(.8, 1.2))
                self.wake.clear()
            except asyncio.TimeoutError:
                pass
            try:
                if not await self.call(self.world.telegram.pending()):
                    since = None
                    continue
                since = now() if since is None else since
                found = await self.call(self.world.telegram.get(0, 0, 1))      # only a look: nothing is confirmed
            except Lost:
                since = None
                continue
            if not found:
                since = None
                continue
            if found[0]["pc"] == self.name:
                return
            wait = (ABSENT if found[0]["pc"] else LOOK) + self.rank * LOOK
            if now() - since >= wait and now() >= self.hold:
                if found[0]["pc"]:
                    self.refused.add(found[0]["id"])                           # "girni does not answer"
                return

    async def listen(self):
        offset, good = 0, now()
        while True:
            try:
                found = await self.call(self.world.telegram.get(offset, 50))
                good = now()
            except Conflict:
                self.hold = now() + HOLD
                return
            except Lost:
                if now() - good > GONE:
                    return
                continue
            for update in found:
                if update["pc"] not in (None, self.name) and update["id"] not in self.refused:
                    return await self.hand_over(update, offset)
                if update["id"] not in self.book:
                    self.book[update["id"]] = "begun"                          # on the disk before anything happens
                    asyncio.ensure_future(self.do(update))
                offset = update["id"] + 1

    async def hand_over(self, update, offset):
        self.world.moves += 1
        if update["id"] > offset:
            try:
                await self.call(self.world.telegram.get(update["id"], 0, 1))   # what is before it is done
            except Lost:
                pass
        other = next(pc for pc in self.world.pcs if pc.name == update["pc"])
        if self.world.link and self.net and other.net and other.up:
            await asyncio.sleep(.15)
            other.wake.set()

    async def do(self, update):
        if update["pc"] not in (None, self.name):
            self.book[update["id"]] = "done"
            self.world.said[update["id"]].append(self.name)
            return
        self.world.did[update["id"]].append((now(), self.name))
        await asyncio.sleep(random.uniform(.1, 3))
        if self.up:
            self.book[update["id"]] = "done"


class World:
    def __init__(self, names, link):
        self.telegram, self.link, self.moves = Telegram(), link, 0
        self.did, self.said = collections.defaultdict(list), collections.defaultdict(list)
        self.pcs = [PC(self, name, rank) for rank, name in enumerate(names)]


async def trouble(world):
    while True:
        await asyncio.sleep(random.expovariate(1 / 60))
        pc = random.choice(world.pcs)
        if random.random() < .5 and pc.up:
            pc.crash()
            await asyncio.sleep(random.choice([1, 5, 40, 200]))
            pc.start()
        elif pc.up:
            pc.net = False
            await asyncio.sleep(random.choice([1, 8, 30, 120]))
            pc.net = True


async def foreign(telegram):
    """Another program with the same token, for 200 s."""
    await asyncio.sleep(120)
    offset, end = 0, now() + 200
    while now() < end:
        try:
            for update in await telegram.get(offset, 50):
                offset = update["id"] + 1
        except Conflict:
            await asyncio.sleep(3)


async def play(names, rough=False, link=False, thief=False):
    world, sent = World(names, link), []
    for pc in world.pcs:
        asyncio.get_running_loop().call_later(random.uniform(0, 5), pc.start)
    await asyncio.sleep(20)
    noise = [asyncio.ensure_future(job) for job in [trouble(world) for _ in range(2 * rough)] + ([foreign(world.telegram)] if thief else [])]
    for _ in range(60):
        await asyncio.sleep(random.expovariate(1 / 12))
        name = random.choice([*names, None])
        sent += [world.telegram.push(name)]
        if random.random() < .1:                # a double tap is a second request; what it may do is decided by the mark (26.4)
            sent += [world.telegram.push(name)]
    for job in noise:
        job.cancel()
    for pc in world.pcs:
        pc.net = True
        pc.up or pc.start()
    await asyncio.sleep(400)
    for pc in world.pcs:
        pc.crash()
    wrong = [u for u in sent if u["pc"] and (len(world.did[u["id"]]) > 1 or any(name != u["pc"] for _, name in world.did[u["id"]]))]
    return (sent, wrong, [world.did[u["id"]][0][0] - u["at"] for u in sent if world.did[u["id"]]],
            sum(not world.did[u["id"]] and not world.said[u["id"]] for u in sent),
            sum(len(world.did[u["id"]]) > 1 for u in sent if not u["pc"]), world.moves)


def main(worlds):
    failed = 0
    for label, names, how in (("2 PCs, calm", "ab", {}), ("2 PCs that reach each other, calm", "ab", {"link": True}), ("3 PCs, calm", "abc", {}),
                              ("2 PCs, crashes and lost lines", "ab", {"rough": True}), ("3 PCs, crashes and lost lines", "abc", {"rough": True}),
                              ("3 PCs that reach each other, crashes and lost lines", "abc", {"rough": True, "link": True}),
                              ("2 PCs and a foreign listener for 200 s", "ab", {"thief": True})):
        sent, wrong, waits, silent, twice, moves = 0, 0, [], 0, 0, 0
        for seed in range(worlds):
            random.seed(seed)
            loop = Loop()
            loop.set_exception_handler(lambda *_: None)
            got = loop.run_until_complete(play(list(names), **how))
            loop.close()
            sent, wrong, waits, silent, twice, moves = (sent + len(got[0]), wrong + len(got[1]), waits + got[2], silent + got[3], twice + got[4], moves + got[5])
        waits.sort()
        failed += wrong
        print(f"{label}: {sent} requests, {moves} moves; done twice or elsewhere {wrong}; no answer at all {silent}; texts drawn by two PCs {twice}; "
              f"wait {waits[len(waits) // 2]:.1f} s (median), {waits[int(len(waits) * .95)]:.1f} s (95 %), {waits[-1]:.0f} s (longest)")
    return bool(failed)


if __name__ == "__main__":
    sys.exit(main(int(sys.argv[1])))
