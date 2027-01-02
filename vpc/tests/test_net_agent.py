"""The network area inside the real agent, asked by browsers: a speed test whose browser goes away, two who want one at
once, refusals, and the record of the traffic from the start of the agent to its end. No program of the PC runs."""
import asyncio
import json
from pathlib import Path

import pytest
from vpc.agent.areas import network
from vpc.agent.context import VpcError
from vpc.agent.network import counters, proxy, speed, speedtest
from vpc.tests.data.net_dev.fakes import SpeedServer, net_folder
from vpc.tests.test_agent_core_world import World, eventually
from vpc.tests.test_net_speed import SHORT


@pytest.fixture
def fresh(tmp_path, monkeypatch):
    """The state of the area as after a start, and a PC whose way out is a cable."""
    net_folder(tmp_path, {"eth0": "1000"})
    monkeypatch.setattr(counters, "NET", str(tmp_path))
    monkeypatch.setattr(speedtest.TEST, "state", dict(speedtest.IDLE))
    monkeypatch.setattr(speed, "PLAN", SHORT)

    async def link(ctx):
        return "eth0", "Cable 1000 Mbit/s"

    async def pinged(ctx, host, count=5):
        if host == "nobody.invalid":
            raise VpcError("failed", "ping: nobody.invalid: Name or service not known")
        return {"sent": count, "received": count, "loss_pct": 0.0, "min_ms": 1.0, "avg_ms": 1.0, "max_ms": 1.0}
    monkeypatch.setattr(speedtest, "link", link)
    monkeypatch.setattr(speedtest.reach, "pinged", pinged)
    return monkeypatch


def in_agent(monkeypatch, work):
    async def go():
        async with SpeedServer() as server:
            monkeypatch.setattr(speed, "BASE", server.base)
            async with World(areas={"network": network}) as world:
                await work(world)
    asyncio.run(go())


def phase(name):
    return lambda m: m["t"] == "ev" and m["data"].get("phase") == name


def test_a_speed_test_ends_for_everybody_when_the_browser_that_began_it_is_gone(fresh):
    async def work(w):
        first, second = await w.browser(), await w.browser()                # both locked: the level is L
        await second.send(t="sub", id=90, topic="speed", args={})
        await second.until(phase("idle"))
        await first.send(t="req", id=1, act="speed.run", args={})
        await second.until(phase("down"))
        busy = await second.req("speed.run")
        assert (busy["ok"], busy["code"]) == (False, "busy")
        await first.close()
        result = (await second.until(phase("done")))["data"]["result"]
        assert result["down_mbps"] > 0 and result["link"] == "Cable 1000 Mbit/s"
        assert (await second.req("speed.history"))["data"] == {"rows": [result]}
        again = await second.req("speed.run")                               # and the next one may begin
        assert again["ok"] and len((await second.req("speed.history"))["data"]["rows"]) == 2
    in_agent(fresh, work)


def test_what_is_wrong_is_refused_with_the_right_word(fresh):
    async def work(w):
        locked = await w.browser()
        assert (await locked.req("net.proxy.set", mode="none"))["code"] == "locked"                 # level U
        for act, args in (("net.ping", {}), ("net.ping", {"host": 5}), ("net.ping", {"host": "a", "count": 9}),
                          ("net.history", {"iface": "eth0", "period": "year"}),
                          ("net.history", {"iface": "x" * 17, "period": "day"})):
            assert (await locked.req(act, **args))["code"] == "bad_args", act
        unknown = await locked.req("net.ping", host="nobody.invalid")
        assert unknown["code"] == "failed" and "not known" in unknown["msg"]
    in_agent(fresh, work)


def test_a_proxy_that_was_refused_or_half_saved_is_read_again(fresh):
    async def work(w):
        network.status.STATUS.kept = "old"
        unlocked = await w.browser(unlocked=True)

        async def fails(ctx, args):
            raise VpcError("failed", "The desktop did not keep this setting.")
        fresh.setattr(proxy, "set_", fails)
        assert (await unlocked.req("net.proxy.set", mode="none"))["msg"] == "The desktop did not keep this setting."
        assert network.status.STATUS.kept is None
    in_agent(fresh, work)


def test_the_record_begins_with_the_agent_and_is_on_the_disk_when_it_ends(fresh):
    folder = []

    async def work(w):
        browser = await w.browser()
        await eventually(lambda: network.RECORD[w.app.state_dir].data)
        answer = await browser.req("net.history", iface="eth0", period="day")
        assert answer["data"]["rows"] == [] and answer["data"]["since"]
        folder.append(w.app.state_dir)
        await w.app.areas.teardown(w.app)
        assert json.loads(Path(w.app.state_dir, "usage.json").read_text())["last"] == {"eth0": [1000, 500]}
    in_agent(fresh, work)
    assert folder[0] not in network.RECORD
