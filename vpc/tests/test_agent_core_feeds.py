"""A feed that fails, one that an action asks to read again, and one whose watchers have gone."""
import asyncio
import time

from test_agent_core_world import World, eventually, in_world

from vpc.agent import topics
from vpc.agent.context import Stream, Topic, VpcError


async def _down(ctx, args):
    raise VpcError("failed", "Docker does not answer.")


@in_world(areas={"x": {"TOPICS": {"live": Topic(0.05, _down)}}})
async def test_one_who_comes_later_hears_why_nothing_comes(w):
    first, second = await w.browser(), await w.browser()
    for browser in (first, second):
        assert (await browser.ask("sub", topic="live"))["ok"]
        assert (await browser.until(lambda m: m["t"] == "res"))["msg"] == "Docker does not answer."
    assert len(w.app.topics.feeds) == 1


def test_a_stream_that_failed_is_begun_anew(monkeypatch):
    monkeypatch.setattr(topics, "AGAIN", 0.02)
    runs = []

    async def flaky(ctx, args, emit):
        runs.append(1)
        if len(runs) == 2:
            await emit({"rows": []})
        raise VpcError("failed", "The journal cannot be read.")

    def said(message):
        return message["t"] == "res" and not message["ok"]

    async def run():
        async with World(areas={"x": {"TOPICS": {"journal": Stream(flaky)}}}) as w:
            b = await w.browser(unlocked=True)
            await b.ask("sub", topic="journal")
            assert (await b.until(said))["msg"] == "The journal cannot be read."
            assert (await b.until(lambda m: m["t"] == "ev"))["data"] == {"rows": []}
            await b.until(said)                 # it worked in between: the same error is news again
            await b.nothing(said, 0.2)          # and after that it is said once, not at every try
            assert len(runs) > 4
            await b.send(t="unsub", id=1)
            await eventually(lambda: not w.app.topics.feeds)
    asyncio.run(run())


def test_an_action_of_an_area_has_its_topics_read_again(monkeypatch):
    """Without this a page shows the old value for one interval, and what is read once stays old for good."""
    monkeypatch.setattr(topics, "APART", 0.3)
    monkeypatch.setattr(topics, "SETTLES", 0.6)
    now, read_at = {"mode": "balanced"}, []

    async def live(ctx, args):
        read_at.append(time.monotonic())
        return dict(now)

    async def once(ctx, args):
        return dict(now)

    async def switch(ctx, args):
        now["mode"] = args["name"]

    async def start_later(ctx, args):           # as a started program: there is nothing to see when the action returns
        asyncio.get_running_loop().call_later(0.2, now.update, {"mode": "started"})

    async def look(ctx, args):
        return {}

    area = {"HANDLERS": {"power.profile": switch, "apps.launch": start_later, "apps.permissions": look},
            "TOPICS": {"live": Topic(60, live), "identity": Topic(None, once)}}

    def shows(number, mode):
        return lambda m: m["t"] == "ev" and m["id"] == number and m["data"]["mode"] == mode

    async def run():
        async with World(areas={"x": area}) as w:
            b = await w.browser(unlocked=True)
            for topic in ("live", "identity"):
                await b.ask("sub", topic=topic)
            await b.until(shows(1, "balanced")), await b.until(shows(2, "balanced"))
            assert (await b.req("power.profile", name="performance"))["ok"]
            await b.until(shows(1, "performance")), await b.until(shows(2, "performance"))
            assert read_at[1] - read_at[0] >= 0.29                  # a rate is a difference: never two readings in one breath
            assert (await b.req("apps.permissions", id="a"))["ok"]     # an action that only looks
            await b.nothing(lambda m: m["t"] == "ev", 1.0)          # what has not changed is not sent again
            assert (await b.req("apps.launch", id="a"))["ok"]
            await b.until(shows(2, "started"))                      # read once more a moment later
    asyncio.run(run())


def test_a_feed_without_watchers_ends_even_when_its_cancel_got_lost():
    """Python 3.10 loses a cancel that comes in the same moment as the answer that wait_for waits for."""
    async def run():
        tasks = []

        async def read(ctx, args):
            feed, = w.app.topics.feeds.values()
            tasks.append(feed.task)
            w.app.topics.leave(next(iter(feed.subs)))       # he leaves as the answer comes
            return {}
        async with World(areas={"x": {"TOPICS": {"live": Topic(0.01, read)}}}) as w:
            b = await w.browser()
            await b.ask("sub", topic="live")
            await eventually(lambda: tasks and tasks[0].done())
    asyncio.run(run())
