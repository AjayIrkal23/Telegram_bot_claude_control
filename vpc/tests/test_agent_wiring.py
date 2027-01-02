"""The joining of the two sides in the agent: what the door says about the front, a `peer_wait` whose bot has hung up,
and the topic of a PC whose links did not start."""
import asyncio
import json
import sys
from pathlib import Path
from types import SimpleNamespace

import pytest
from test_agent_core_chat import chat
from test_agent_core_world import World, eventually

from vpc.agent import env as programs
from vpc.agent.areas import pcs as area
from vpc.agent.peers import PeerLinks
from vpc.common import pcs
from vpc.common.pcs import Peer
from vpc.common.protocol import VpcError

sys.path.insert(0, str(Path(__file__).with_name("data") / "transfer"))
from both import HOST, between  # noqa: E402

SAYS = """#!/usr/bin/env python3
import os, sys
for line in os.environ["VPCT_SAYS"].split(";"):
    print(line, flush=True)
for line in sys.stdin:
    pass
"""


@pytest.mark.parametrize("said, links, why", [
    ('{"links": 0, "why": "blocked"}', 0, "blocked"),
    ('{"links": 0, "why": "limit"};{"links": 2}', 2, None),
    ('{"links": 0, "why": "something else"}', 0, None),
])
def test_why_the_front_refuses_this_pc(tmp_path, monkeypatch, said, links, why):
    door = tmp_path / "door"
    door.write_text(SAYS)
    door.chmod(0o755)
    monkeypatch.setenv("VPCT_SAYS", said)

    async def run():
        async with World(door_bin=str(door)) as w:
            await eventually(lambda: w.app.door.runs)
            await asyncio.sleep(0.5)
            status = (await chat(w, "status"))["ok"]
            assert (status["links"], status.get("why")) == (links, why)
    asyncio.run(asyncio.wait_for(run(), 60))


def test_a_bot_that_hung_up_takes_nothing():
    async def run():
        async with World(areas={"pcs": area}) as w:
            _, writer = await asyncio.open_unix_connection(f"{w.dir}/ctl.sock")
            writer.write(json.dumps({"cmd": "peer_wait"}).encode() + b"\n")
            await eventually(lambda: w.app.peers.box.turn == 1)
            writer.close()
            await asyncio.sleep(0.2)
            item = {"from": "bravo", "op": "question", "args": {"chat": 1}}
            w.app.peers.box.question("pc-b.example.org", item)
            await asyncio.sleep(0.2)
            assert (await chat(w, "peer_wait"))["ok"] == item
    asyncio.run(asyncio.wait_for(run(), 60))


@pytest.mark.parametrize("work", [area.read, area.peers, area.peer, area.peer_wait, area.bot_state])
def test_without_links_the_area_says_not_supported(work):
    ctx = SimpleNamespace(app=SimpleNamespace(peers=None, pc="mercy"))
    with pytest.raises(VpcError) as caught:
        asyncio.run(work(ctx, {}))
    assert caught.value.code == "not_supported"


def test_the_screen_and_the_talk_keep_their_own_list_of_gstreamer_plugins(monkeypatch):
    """vpc-agent.service sets GST_REGISTRY; the desktop's environment, which those programs get, does not have it."""
    async def busctl(argv, *_, **__):
        return 0, json.dumps({"data": ["DISPLAY=:1", "PATH=/usr/bin"]}), ""
    monkeypatch.setattr(programs, "run", busctl)
    monkeypatch.setenv("GST_REGISTRY", "/home/x/.local/state/vpc/gstreamer.registry")
    env = asyncio.run(programs.desktop_env())
    assert env["GST_REGISTRY"] == "/home/x/.local/state/vpc/gstreamer.registry" and env["DISPLAY"] == ":1"
    monkeypatch.delenv("GST_REGISTRY")
    assert "GST_REGISTRY" not in asyncio.run(programs.desktop_env())


def test_no_test_reads_the_settings_of_this_pc(tmp_path, monkeypatch):
    """On a PC that is set up, its own agent.json would name the PC in every test that asks `vpc.common.pcs`."""
    (tmp_path / ".config" / "vpc").mkdir(parents=True)
    (tmp_path / ".config" / "vpc" / "agent.json").write_text('{"pc": "ghost", "host": "g.example.org"}')
    monkeypatch.setenv("HOME", str(tmp_path))
    monkeypatch.delenv("VPC_TEST", raising=False)
    pcs.use(None)
    assert pcs.me().name != "ghost"


@pytest.mark.parametrize("still, code", [(False, "off_list"), (True, "cut")])
def test_a_copy_to_a_pc_that_left_the_list_says_why(tmp_path, monkeypatch, still, code):
    """Taken off: its name is gone. Another address: the name stays, and the line to the old one broke."""
    @between
    async def body(p):
        p.make(a=10, b=10)
        await p.hand_over(["a"], of="2", copy="e" * 12)
        await eventually(lambda: p.row()["files_done"] == 1)
        listed = [Peer("pc-new.docketrun.in", "girni", "linux", True, "mine", "R")] if still else []
        links = PeerLinks(p.w.app, listed=lambda: listed, others=lambda: ())
        links.known, links.session = {HOST}, None
        monkeypatch.setattr(links, "_dial", lambda host: asyncio.sleep(0))      # nobody is dialled in this test
        links.reload()
        assert (await p.over("failed"))["code"] == code
    body(tmp_path, monkeypatch)
