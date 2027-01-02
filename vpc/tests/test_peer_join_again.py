"""Joining and the list, when something comes in between (contracts 27.4, 27.5, 27.8): the agent starts anew, the PC is
off, a stranger knocks for ever, a PC is taken off while files are on the way to it."""
import asyncio
import json
from types import SimpleNamespace

import aiohttp
from test_peer_link_lab import A, B, eventually, nothing_of_this_pc, run  # noqa: F401

from vpc.agent import peers as module
from vpc.common.pcs import Peer
from vpc.common.protocol import VpcError

ASKED = {"t": "join", "id": "0a0b0c0d", "card": "{}", "mac": "m"}
NO = {"t": "join_no", "code": "not_found", "msg": "?"}


@run
async def test_a_joining_goes_on_when_the_agent_starts_again(pair, monkeypatch):
    """vpc-root says `join` once; an agent that starts while this PC is joining asks all the same."""
    monkeypatch.setattr(module.peerjoin, "EVERY", 0.02)
    pair.b.root.answers["peer_key"] = VpcError("not_found", "not joined yet")
    states = iter([VpcError("failed", "vpc-root is away"), {"joining": {"name": "bravo", "until": 2000000000}}])
    pair.a.root.answers["peer_state"] = lambda fields: next(states)
    pair.a.root.answers["peer_join_begin"] = {"message": ASKED}
    pair.b.root.answers["peer_join"] = {"message": {"t": "join_ok", "card": "{}", "mac": "m"}}
    pair.a.root.answers["peer_join_end"] = {"peer": {"name": "bravo", "host": B}}
    await pair.a.peers.start()
    await eventually(lambda: pair.a.root.of("peer_join_end"))
    assert [f["message"] for f in pair.b.root.of("peer_join")] == [ASKED]


@run
async def test_the_new_pc_dials_again_as_soon_as_the_other_one_knows_it(pair, monkeypatch):
    """It has the inviting PC on its list first (root/auth/joining.py), so its first call is turned away, and without a
    word it would wait for its pause: 5 s, and up to 5 minutes when the inviting PC was off."""
    monkeypatch.setattr(module.peerwire, "PAUSE", 60)
    entry = pair.b.listed.pop()

    def peer_join(fields):
        pair.b.listed.append(entry)
        return {"message": {"t": "join_ok", "card": "{}", "mac": "m"}}
    pair.b.root.answers["peer_join"] = peer_join
    pair.a.root.answers["peer_join_begin"] = {"message": ASKED}
    pair.a.root.answers["peer_join_end"] = {"peer": {"name": "bravo", "host": B}}
    await pair.b.peers.start()
    await pair.a.peers.start()
    await eventually(lambda: pair.arrived and not pair.a.peers.calling)
    assert not pair.a.peers.links
    pair.a.peers.join(B)
    await eventually(lambda: B in pair.a.peers.links and A in pair.b.peers.links)


@run
async def test_the_inviting_pc_dials_one_that_was_set_up_anew_at_once(pair, monkeypatch):
    """The other way round: it still has that PC on its list, and has called it in vain all the time it was gone."""
    monkeypatch.setattr(module.peerwire, "PAUSE", 60)
    entry = pair.b.listed.pop()
    pair.a.root.answers["peer_join"] = {"message": {"t": "join_ok", "card": "{}", "mac": "m"}}
    pair.b.root.answers["peer_join_begin"] = {"message": ASKED}
    pair.b.root.answers["peer_join_end"] = {"peer": {"name": "alfa", "host": A}}
    await pair.b.peers.start()
    await pair.a.peers.start()
    await eventually(lambda: pair.arrived and not pair.a.peers.calling)
    pair.b.listed.append(entry)                 # its setup takes the invitation
    pair.b.peers.join(A)
    await eventually(lambda: B in pair.a.peers.links and A in pair.b.peers.links)


@run
async def test_off_stops_the_asking_to_join_too(pair, monkeypatch):
    monkeypatch.setattr(module.peerjoin, "EVERY", 0.02)
    pair.a.off = True
    pair.a.root.answers["peer_join_begin"] = VpcError("not_found", "no")
    await pair.a.peers.start()
    pair.a.peers.join(B)
    await asyncio.sleep(0.2)
    assert not pair.a.root.of("peer_join_begin")
    pair.a.off = False
    await eventually(lambda: pair.a.peers.joins[B].done())
    assert pair.a.root.of("peer_join_begin")


@run
async def test_a_stranger_cannot_fill_the_audit_log(pair, _):
    """Anybody who knows the address can send a `join` for ever: 20 lines in an hour, and it is answered all along."""
    pair.b.root.answers["peer_join"] = {"message": NO}
    async with aiohttp.ClientSession() as session:
        async def knock():
            async with session.ws_connect(pair.a.peers.url(B)) as ws:
                await ws.send_str(json.dumps(ASKED))
                assert json.loads((await ws.receive(timeout=5)).data) == NO
                await ws.receive(timeout=5)                             # the other side closes
        for _ in range(25):
            await knock()
        assert len(pair.b.root.of("log")) == 20
        pair.b.later(3601)
        await knock()
        assert len(pair.b.root.of("log")) == 21


@run
async def test_copies_to_a_pc_that_is_taken_off_stop(pair, _):
    """Those to a PC that is still known, also only through the listing PC, go on."""
    copies, stopped = {}, []

    def copy(number: int, host: str):
        def stop(code=None):
            stopped.append(copies.pop(number).host)
        copies[number] = SimpleNamespace(host=host, to="bravo", stop=stop)

    copy(1, B), copy(2, "pc-c.example.org"), copy(3, B)
    pair.a.transfers = SimpleNamespace(copies=SimpleNamespace(all=copies))
    pair.a.peers.others = lambda: (Peer("pc-c.example.org", "cesar", "linux", False),)
    await pair.a.peers.start()
    pair.a.peers.reload()
    assert not stopped
    pair.a.listed.clear()
    pair.a.peers.reload()
    assert stopped == [B, B] and list(copies) == [2]
