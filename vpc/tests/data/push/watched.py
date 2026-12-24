"""The real agent with a test clock, a fake vpc-root and faked topics, for the watchers of contracts 19.6."""

import asyncio
import functools

from test_agent_core_world import World

from vpc.agent.areas import push
from vpc.agent.context import Topic

WANTED = ["job", "disk", "away"]


class Watched(World):
    """`terms` and `disks` are what the topics give; `reads` counts how often each was asked."""

    def __init__(self, wanted=WANTED, **config):
        self.terms, self.disks, self.reads = [], [], []

        def topic(name, give):
            async def read(ctx, args):
                self.reads.append(name)
                return give()

            return Topic(5, read)

        feeds = {
            "TOPICS": {
                "terms": topic("terms", lambda: {"rows": self.terms}),
                "slow": topic("slow", lambda: {"disks": self.disks}),
            }
        }
        super().__init__(areas={"push": push, "feeds": feeds}, **config)
        self.root.answers |= {"read": {"wanted": wanted}, "notice": True}

    def told(self) -> list[tuple]:
        return [
            tuple(call[key] for key in ("kind", "text", "view", "tag", "silent")) for call in self.root.of("notice")
        ]

    async def step(self, seconds: float, times: int = 1):
        """The clock goes on, and everybody has looked at it."""
        for _ in range(times):
            self.later(seconds)
            await asyncio.sleep(0.12)

    def job(self, title: str = "Upgrade 12 packages", **over) -> dict:
        """A job of vpc-root, as its event brings it."""
        made = {
            "id": "j1",
            "title": title,
            "kind": "pkg.apt.upgrade",
            "state": "running",
            "progress": None,
            "line": "secret line",
            "started": self.app.clock.now(),
            "root": True,
            **over,
        }
        self.root.event("job", **made)
        return made


def watched(test=None, **options):
    if test is None:
        return functools.partial(watched, **options)

    @functools.wraps(test)
    def run(*args, **given):
        async def scenario():
            async with Watched(**options) as w:
                await asyncio.sleep(0.1)
                await asyncio.wait_for(test(w, *args, **given), 40)

        asyncio.run(scenario())

    del run.__wrapped__  # pytest shall not ask for a fixture `w`
    return run
