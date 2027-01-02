"""From what the agent sees to the notification on his phone: the real agent on the real socket of the real vpc-root, with
only the push service, the clock and the figures of the PC being the test's (contracts 8, 19.5, 19.6)."""

import asyncio
import contextlib
import json
import shutil
import tempfile

import pytest

from vpc.agent.app import App
from vpc.agent.areas import Areas, push
from vpc.agent.context import Topic
from vpc.agent.push import away
from vpc.root.push import pusher
from vpc.tests.data.push.world import ALL, hand_in, subscribed, world
from vpc.tests.fixtures.rootlab import browser, lab, scenario, telegram  # noqa: F401

GB = 1024**3
STRANGE = "<b>web</b> \u202e\x07" + "a very long name " * 20


@pytest.fixture(autouse=True)
def quick(monkeypatch):
    monkeypatch.setattr(pusher, "POLL", 0.02)


class Agent:
    """`terms` and `disks` are what the PC shows."""

    def __init__(self, it):
        self.it, self.terms, self.disks, self.reads = it, [], [], 0

        def topic(give):
            async def read(ctx, args):
                self.reads += 1
                return give()

            return Topic(5, read)

        self.feeds = {"terms": topic(lambda: {"rows": self.terms}), "slow": topic(lambda: {"disks": self.disks})}
        self.dir = tempfile.mkdtemp(prefix="vpcb")

    async def start(self) -> None:
        feeds = type("Feeds", (), {"TOPICS": self.feeds})
        front = {"front": {"addr": "pc.docketrun.in:443", "cert_sha256": "", "key": ""}}
        given = {key: self.it.settings[key] for key in ("pc", "host", "shared", "origins", "clock", "root_socket")}
        self.app = App({**given, **front, "state_dir": self.dir, "web_root": self.dir}, Areas({"push": push, "feeds": feeds}))
        self.app.clock.poll = 0.02
        self.app.door.start = lambda: None
        await self.app.start()

    async def step(self, seconds: float, times: int = 1) -> None:
        for _ in range(times):
            self.it.pass_time(seconds)
            await asyncio.sleep(0.15)

    def job(self, number: int, state: str, title: str = "Upgrade 12 packages") -> None:
        """As jobs.py of vpc-root says it, over the socket."""
        self.begun = getattr(self, "begun", None) or round(self.it.core.clock.wall())
        self.it.server.emit(
            {"event": "job", "id": f"j{number:012x}", "title": title, "kind": "pkg.apt.upgrade", "state": state}
            | {"progress": None, "line": "", "started": self.begun, "root": True}
        )


@contextlib.asynccontextmanager
async def both(lab, **given):
    async with world(lab, **given) as (it, service):
        it.core.emit = it.server.emit
        phone = await subscribed(it, service)
        agent = Agent(it)
        await agent.start()
        try:
            yield agent, service, phone
        finally:
            await agent.app.stop()
            shutil.rmtree(agent.dir, ignore_errors=True)


@scenario
async def test_what_the_agent_sees_arrives_with_the_right_words_and_opens_the_right_page(lab, monkeypatch):
    up = {"pc-girni.docketrun.in": True}

    async def answers(addr, host):
        return up.get(host, True)

    monkeypatch.setattr(away, "answers", answers)
    async with both(lab) as (agent, service, _):
        npm = {"id": "t1", "title": STRANGE, "command": "npm", "dead": False}
        agent.job(1, "running")
        agent.terms = [npm]
        await asyncio.sleep(0.4)
        await agent.step(61, 2)
        agent.job(1, "failed")
        agent.terms = [{**npm, "command": "zsh"}]
        agent.disks = [{"mount": "/", "fs": "ext4", "total": 466 * GB, "used": 461 * GB, "avail": 4 * GB}]
        up["pc-girni.docketrun.in"] = False
        await asyncio.sleep(0.4)
        await agent.step(61, 6)
        shown = {one["tag"]: (one["body"], one["navigate"].partition("?")[2]) for one in service.shown()}
        assert shown.keys() == {"mercy:job:j000000000001", "mercy:term:t1", "mercy:disk:/", "mercy:away:girni"}
        assert shown["mercy:job:j000000000001"] == ("Upgrade 12 packages has failed.", "pc=mercy&view=activity")
        assert shown["mercy:disk:/"] == ("The disk / is nearly full: 4 GB of 466 free.", "pc=mercy&view=overview")
        assert shown["mercy:away:girni"][0].startswith("girni has not answered since ") and not shown["mercy:away:girni"][1]
        words, page = shown["mercy:term:t1"]
        assert words.startswith("npm in <b>web</b> a very long name") and words.endswith(" has ended.")
        assert page.endswith("terminal")
        assert len(service.kept) == 4 and {one["size"] for one in service.kept} <= {512, 1024}


@scenario
async def test_after_lock_everything_the_agent_looks_at_nothing_until_the_page_is_back(lab):
    async with both(lab) as (agent, service, phone):
        agent.disks = [{"mount": "/", "fs": "ext4", "total": 466 * GB, "used": 461 * GB, "avail": 4 * GB}]
        await agent.it.admin("lock_all")
        await agent.step(31, 2)
        agent.reads = 0
        await agent.step(301, 2)
        assert agent.reads == 0 and service.seen == []
        await phone.who.auth()
        await phone.who.unlock()
        await hand_in(phone.who, phone.sub)
        await agent.step(31, 2)
        await agent.step(301, 2)
        assert [one["tag"] for one in service.shown()] == ["mercy:disk:/"]


@scenario
async def test_twenty_an_hour_and_the_full_disk_is_told_when_there_is_room_again(lab):
    async with both(lab) as (agent, service, _):
        for number in range(25):
            agent.job(number, "running", f"Job {number}")
        await asyncio.sleep(0.4)
        await agent.step(61)
        for number in range(25):
            agent.job(number, "done", f"Job {number}")
        await agent.it.settle(lambda: len(service.kept) == 20, 10)
        agent.disks = [{"mount": "/", "fs": "ext4", "total": 466 * GB, "used": 461 * GB, "avail": 4 * GB}]
        await agent.step(301, 2)
        assert len(service.kept) == 20 and json.loads(open(f"{agent.dir}/watch.json").read())["disks"] == []
        await agent.step(3300)
        await agent.step(301)
        assert [one["tag"] for one in service.shown()][20:] == ["mercy:disk:/"]


@scenario
async def test_vpc_root_is_started_again_while_something_runs(lab):
    async with both(lab) as (agent, service, _):
        it = agent.it
        root = {"id": "r1", "title": "root", "command": "apt", "dead": False, "root": True}
        agent.job(1, "running")
        agent.terms = [root]
        await asyncio.sleep(0.4)
        await agent.step(40, 2)
        agent.terms = []
        await it.__aexit__()
        await agent.step(11)
        await it.__aenter__()
        it.core.emit = it.server.emit
        await it.settle(lambda: agent.app.root.up, 10)
        agent.terms = [{**root, "command": "bash"}]
        agent.job(1, "done")
        await asyncio.sleep(0.4)
        await agent.step(11, 3)
        assert sorted(one["body"] for one in service.shown()) == ["Upgrade 12 packages has ended.", "apt in root has ended."]
        assert await it.op("read", what="push") == {"wanted": ALL}
