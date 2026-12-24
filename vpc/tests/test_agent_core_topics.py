"""Topics: once for all who watch, nothing for nobody, a slow browser, the unlock, errors."""
import asyncio

from test_agent_core_world import World, eventually, in_world

from vpc.agent.context import Stream, Topic, VpcError
from vpc.agent.outbox import Outbox


class Counting:
    def __init__(self):
        self.reads = self.slow = self.running = self.ended = 0
        self.fail: Exception | None = None

    async def read(self, ctx, args):
        self.reads += 1
        self.slow += "slow" in args
        if self.fail:
            raise self.fail
        return {"n": self.reads, "unlocked": ctx.unlocked, "device": ctx.device, **args}

    async def run(self, ctx, args, emit):
        self.running += 1
        try:
            n = 0
            while True:
                n += 1
                await emit({"n": n, "fill": "x" * args.get("size", 0)})
                self.last = n
                await asyncio.sleep(0)
        finally:
            self.ended += 1


def _area(c: Counting) -> dict:
    return {"TOPICS": {"live": Topic(0.05, c.read), "identity": Topic(None, c.read), "services": Topic(0.05, c.read),
                       "journal": Stream(c.run)}}


def topic_test(function):
    def test():
        async def run():
            c = Counting()
            async with World(areas={"x": _area(c)}) as w:
                await function(w, c)
        asyncio.run(run())
    test.__name__ = function.__name__
    return test


def ev(number):
    return lambda m: m["t"] == "ev" and m["id"] == number


@topic_test
async def test_subscribe_and_unsubscribe(w, c):
    b = await w.browser()
    await b.send(t="sub", id=7, topic="live", args={"a": 1})
    first, second = await b.until(lambda m: True), await b.until(lambda m: True)
    assert first == {"t": "res", "id": 7, "ok": True, "data": None}      # the answer comes first
    assert second["t"] == "ev" and second["data"]["a"] == 1
    assert (await b.until(ev(7)))["data"]["n"] > 1
    await b.send(t="unsub", id=7)
    await eventually(lambda: not w.app.topics.feeds)
    b.seen.clear()
    reads = c.reads
    await asyncio.sleep(0.2)
    assert c.reads == reads                                                      # nobody watches: nothing is read
    assert (await b.ask("sub", topic="nonsense"))["code"] == "not_found"
    assert (await b.ask("sub", topic=["live"]))["code"] == "not_found"
    assert (await b.ask("sub", topic="live", args=[1]))["code"] == "bad_args"
    assert (await b.ask("sub", topic="sound"))["code"] == "not_supported"         # its area is not there


@topic_test
async def test_one_reading_for_all_who_watch_the_same(w, c):
    one, two, three = await w.browser(), await w.browser(), await w.browser()
    for b in (one, two):
        await b.send(t="sub", id=1, topic="live", args={})
    await three.send(t="sub", id=1, topic="live", args={"other": True})
    for b in (one, two, three):
        await b.until(ev(1))
    assert len(w.app.topics.feeds) == 2
    await one.close()
    await eventually(lambda: len(w.app.sessions) == 2)
    assert (await two.until(ev(1)))["data"]["n"]
    for b in (two, three):
        await b.close()
    await eventually(lambda: not w.app.topics.feeds)


@topic_test
async def test_once_is_once_for_each(w, c):
    b = await w.browser()
    await b.ask("sub", topic="identity")
    await b.until(ev(1))
    await b.nothing(ev(1), 0.2)
    await b.ask("sub", topic="identity")
    await b.until(ev(2))
    assert c.reads == 2


@topic_test
async def test_a_topic_behind_the_unlock(w, c):
    b = await w.browser()
    assert (await b.ask("sub", topic="services"))["code"] == "locked" and c.reads == 0
    await b.ask("unlock", seal={})
    assert (await b.ask("sub", topic="services"))["ok"]
    services = b.number
    await b.ask("sub", topic="live")
    live = b.number
    assert (await b.until(ev(live)))["data"]["unlocked"] is True
    w.root.unlocked.clear()
    w.root.event("locked", sid=b.ready["sid"], reason="idle")
    assert (await b.kind("locked"))["reason"] == "idle"
    b.seen.clear()
    await b.until(lambda m: ev(live)(m) and m["data"]["unlocked"] is False)      # what only looks goes on
    b.seen.clear()
    await b.nothing(ev(services), 0.2)
    assert not b.ws.closed


@topic_test
async def test_an_error_is_said_once_and_ends_with_the_next_figures(w, c):
    c.fail = VpcError("failed", "Docker does not answer.")
    b = await w.browser()
    assert (await b.ask("sub", topic="live"))["ok"]
    error = await b.until(lambda m: m["t"] == "res" and m["id"] == 1)
    assert (error["ok"], error["code"], error["msg"]) == (False, "failed", "Docker does not answer.")
    await b.nothing(lambda m: m["t"] == "res", 0.2)
    c.fail = RuntimeError("inside")
    assert "inside" not in (await b.until(lambda m: m["t"] == "res"))["msg"]
    c.fail = None
    await b.until(ev(1))


@in_world(areas={"x": {"TOPICS": {"live": Topic(0.05, lambda ctx, args: _nan())}}})
async def test_an_answer_that_no_browser_can_read(w):
    b = await w.browser()
    await b.ask("sub", topic="live")
    assert (await b.until(lambda m: m["t"] == "res"))["code"] == "failed"


async def _nan():
    return {"load": float("nan")}


@topic_test
async def test_a_slow_browser_holds_one_event_and_nothing_is_read_for_it(w, c):
    slow, quick = await w.browser(), await w.browser()
    await slow.ask("sub", topic="live", args={"fill": "x" * 100_000, "slow": True})
    await quick.ask("sub", topic="live")
    slow.ws._conn.protocol.pause_reading()                  # it takes nothing from its socket any more
    out = slow.session.out
    await asyncio.sleep(0.8)                                # what the sockets in between hold is full by now
    assert out.waits(("ev", 1)) and out.size < 101_000
    slow_reads, all_reads = c.slow, c.reads
    await asyncio.sleep(0.3)
    assert c.slow == slow_reads and out.size < 101_000
    assert c.reads > all_reads + 2                          # nobody else waits for it
    slow.ws._conn.protocol.resume_reading()
    await eventually(lambda: c.slow > slow_reads + 2)


@topic_test
async def test_a_stream_waits_for_its_browser(w, c):
    b = await w.browser(unlocked=True)
    await b.ask("sub", topic="journal", args={"size": 50_000})
    b.ws._conn.protocol.pause_reading()
    await asyncio.sleep(0.2)
    stands = c.last
    await asyncio.sleep(0.2)
    assert c.last == stands < 40 and b.session.out.size < 100_000
    b.ws._conn.protocol.resume_reading()
    await b.until(lambda m: m["t"] == "ev" and m["data"]["n"] > stands)
    await b.send(t="unsub", id=1)
    await eventually(lambda: c.ended == 1)


@topic_test
async def test_a_lost_connection_ends_its_streams(w, c):
    b = await w.browser(unlocked=True)
    await b.ask("sub", topic="journal")
    b.ws._conn.transport.abort()
    await eventually(lambda: c.ended == 1 and not w.app.sessions and not w.app.topics.feeds)


class _Stuck:
    """A socket that takes nothing."""
    cuts = 0

    async def send_str(self, text):
        await asyncio.sleep(3600)

    def cut(self):
        self.cuts += 1


def test_the_box_cuts_a_browser_that_takes_nothing():
    async def run():
        ws = _Stuck()
        out = Outbox(ws, full=1000)
        task = asyncio.ensure_future(out.run())
        for _ in range(50):
            out.put("x" * 100, key="same")
        assert ws.cuts == 0 and out.size <= 200
        for _ in range(20):
            out.put("x" * 100)
        assert ws.cuts == 1 and out.size == 0 and out.ended
        out.put("more")
        assert out.size == 0
        task.cancel()
    asyncio.run(run())


@topic_test
async def test_too_many_topics(w, c):
    b = await w.browser()
    for n in range(64):
        assert (await b.ask("sub", topic="live", args={"n": n % 2}))["ok"]
    assert (await b.ask("sub", topic="live"))["code"] == "busy"
    await b.send(t="sub", id=5, topic="live", args={})
    assert (await b.until(lambda m: m["t"] == "res" and m["id"] == 5))["code"] == "busy"     # a number in use
