"""Changes of vpc-root as the agent passes them on, and the door that hangs up for them."""
import asyncio

import pytest
from test_agent_core_changes import area, begin, fake, state  # noqa: F401 - area is a fixture that works by itself
from test_agent_core_world import World, eventually, in_world

from vpc.agent.context import VpcError

DOOR = """#!/usr/bin/env python3
import os, signal, sys
log = open(os.environ["VPCT_DOOR"], "a", buffering=1)
signal.signal(signal.SIGHUP, lambda *_: log.write("hup\\n"))
log.write("start " + " ".join(sys.argv[1:]) + "\\n")
print('{"links": 6}', flush=True)
for line in sys.stdin:
    log.write("in " + line)
log.write("end\\n")
"""


def test_changes_of_vpc_root(tmp_path, monkeypatch):
    door, log = tmp_path / "door", tmp_path / "log"
    door.write_text(DOOR)
    door.chmod(0o755)
    monkeypatch.setenv("VPCT_DOOR", str(log))

    async def run():
        async with World(areas={"fake": fake}, door_bin=str(door)) as w:
            await eventually(lambda: w.app.door.links == 6)
            b, web = await w.browser(unlocked=True), await w.browser("laptop")
            change = {"id": "r1", "kind": "rev", "what": "DNS of Home", "net": True, "seconds_left": 60,
                      "keep_act": "change.keep_root"}
            w.root.event("change", **change, state="applying")
            assert (await b.until(state("applying")))["change"] == change | {"state": "applying"}
            await asyncio.sleep(0.1)
            assert "hup" not in log.read_text()
            w.root.event("change", **change, state="pending")
            await b.until(state("pending"))
            await eventually(lambda: log.read_text().count("hup") == 1)          # links and sockets become new
            w.root.event("change", **change, state="pending")
            await b.until(state("pending"))
            # one change at a time, on both sides
            assert (await b.req("settings.set", id="a.text", value="2"))["code"] == "busy"
            # a browser sees nothing before its unlock, then it is told
            await web.nothing(lambda m: m["t"] == "change", 0.1)
            w.later(20)
            await web.ask("unlock", seal={})
            assert 38 <= (await web.until(state("pending")))["change"]["seconds_left"] <= 40
            w.root.event("change", **change, state="kept")
            await b.until(state("kept"))
            assert log.read_text().count("hup") == 1
            # the agent's own change stops vpc-root's, before anything is sent there; one that is no change goes on
            await begin(b)
            acts = len(w.root.of("act"))
            assert (await b.signed("net.dns.set", uuid="u", auto=True))["code"] == "busy"
            assert len(w.root.of("act")) == acts
            w.root.acts["power.reboot"] = {"change": {"id": "r2", "kind": "count"}}
            assert (await b.signed("power.reboot", delay_min=15))["ok"]
            w.root.event("change", id="r2", kind="count", what="Restart", net=False, seconds_left=900, state="pending",
                         undo_act="power.cancel")
            assert log.read_text().count("hup") == 1
            late = await w.browser()
            shown = [(await late.kind("change"))["change"] for _ in range(2)]
            assert {one["id"] for one in shown} >= {"r2"}
            w.later(1)
            await b.until(lambda m: state("pending")(m) and m["change"]["kind"] == "rev" and not m["change"]["net"])
            w.later(61)
            await b.until(state("reverted"))
            assert not w.app.changes.busy()                 # a planned restart is in nobody's way
        assert log.read_text().splitlines()[-1] == "end"
    asyncio.run(run())


@in_world()
async def test_a_change_that_was_there_before_the_agent(w):
    w.root.replay = [("change", {"id": "r1", "kind": "rev", "what": "x", "net": True, "seconds_left": 50,
                                 "state": "pending"})]
    await w.restart()
    b = await w.browser()
    assert (await b.until(state("pending")))["change"]["id"] == "r1"
    with pytest.raises(VpcError):
        await w.app.ctx.guard("rev", "x", 60, None, None, fake.restore)
