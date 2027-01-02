"""When a PC dials again, and what a stranger's hello may not do (contracts 27.4)."""
import asyncio

import aiohttp
from test_peer_link_lab import A, B, eventually, nothing_of_this_pc, run  # noqa: F401

from vpc.agent import peerwire
from vpc.agent.app import App
from vpc.common.protocol import b64u


@run
async def test_a_hung_up_door_dials_again_at_once(pair, monkeypatch):
    monkeypatch.setattr(peerwire, "PAUSE", 60)              # without a word it would wait that long
    good = pair.a.peers.url
    pair.a.peers.url = lambda host: "http://127.0.0.1:1/ws/peer"
    await pair.a.peers.start()
    await asyncio.sleep(0.2)
    pair.a.peers.url = good
    pair.a.peers.redial()
    await eventually(lambda: B in pair.a.peers.links)


@run
async def test_a_pc_that_left_the_list_loses_its_link_and_gets_no_new_one(pair, _):
    """Also when nobody has told it so, and it still has this PC on its own list."""
    await pair.linked()
    pair.b.listed.clear()
    pair.b.peers.reload()
    await eventually(lambda: A not in pair.b.peers.links and B not in pair.a.peers.links)
    assert await pair.a.peers.connect(B) is None
    assert not pair.b.peers.links


def test_the_agent_says_so_when_it_hangs_the_door_up():
    said = []
    app = App.__new__(App)
    app.changes = type("C", (), {"from_root": lambda self, data: True})()
    app.door = type("D", (), {"hang_up": lambda self: said.append("door")})()
    app.peers = type("P", (), {"redial": lambda self: said.append("peers")})()
    app._event({"event": "change"})
    assert said == ["door", "peers"]


@run
async def test_a_stranger_who_knows_the_name_marks_no_pc_as_behind(pair, _):
    await pair.b.peers.start()                              # it waits to be called
    async with aiohttp.ClientSession() as session:
        ws = await session.ws_connect(pair.a.peers.url(B))
        await ws.send_str(peerwire.hello(A, b64u(bytes(32))).replace('"v":1', '"v":2'))
        assert (await ws.receive(timeout=5)).data == 4002
    await eventually(lambda: A in pair.b.peers.links)       # it asked the PC itself, which is of this version
    assert pair.b.peers.outdated == {}
