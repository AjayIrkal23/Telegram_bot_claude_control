"""The link between two PCs (contracts 27.4): who dials, numbering and mac, one link when both start at once, who is
a stranger, versions, and that what is broken or unknown does no harm."""
import asyncio
import hashlib
import hmac
import json

import aiohttp
import pytest
from test_peer_link_lab import A, B, KEYS, App, eventually, nothing_of_this_pc, run  # noqa: F401

from vpc.agent import peers as module
from vpc.agent import peerwire
from vpc.common.protocol import VpcError, b64u, lp


@pytest.mark.parametrize("one,two", [(A, B), ("pc.docketrun.in", "pc-girni.docketrun.in"), ("a.b", "a.bb")])
def test_never_both_dial_and_never_both_wait(one, two):
    assert peerwire.calls(one, two) != peerwire.calls(two, one)


def test_the_pauses_double_up_to_five_minutes():
    pauses, last = [], 0
    for _ in range(9):
        last = peerwire.pause(last)
        pauses.append(last)
    assert pauses == [5, 10, 20, 40, 80, 160, 300, 300, 300]


def test_numbering_and_mac_on_recorded_bytes():
    one = peerwire.Wire(KEYS)
    other = peerwire.Wire({"out": KEYS["in"], "in": KEYS["out"]})
    sent = one.seal({"id": 1, "op": "card", "args": {}})
    body = '{"id":1,"op":"card","args":{},"v":1}'
    mac = hmac.new(b"o" * 32, lp("vpc1 peer msg", (1).to_bytes(8, "big"), body), hashlib.sha256).digest()
    assert json.loads(sent) == {"n": 1, "b": body, "mac": b64u(mac)}
    assert other.open(sent)["op"] == "card"
    with pytest.raises(ValueError):
        other.open(sent)                                            # the same number again
    next_one = one.seal({"id": 2, "op": "page", "args": {}})
    for changed in (next_one.replace("page", "gone"), next_one.replace('"n":2', '"n":3'), "{}", "no json",
                    next_one.replace("mac", "max"), one.seal({"id": 3})):
        with pytest.raises(ValueError):
            other.open(changed)
    assert other.open(next_one)["op"] == "page"
    with pytest.raises(ValueError):
        one.seal({"big": "x" * peerwire.MOST})
    with pytest.raises(ValueError):
        peerwire.read("[" * 9000, peerwire.FIRST_MOST)


@run
async def test_both_start_at_once_and_one_link_stands(pair, _):
    await pair.linked()
    await asyncio.sleep(0.2)
    assert pair.arrived == [f"https://{B}"]                 # one side dialled, with the host that it calls as Origin
    assert not pair.b.peers.dialers and list(pair.a.peers.dialers) == [B]
    await eventually(lambda: pair.a.root.of("peer_card") and pair.b.root.of("peer_card"))
    assert pair.a.root.of("peer_card")[0] == {"host": B, "card": {"name": "bravo", "host": B}}
    assert [f["client"] for f in pair.a.root.of("peer_key")] == [True]
    assert [f["client"] for f in pair.b.root.of("peer_key")] == [False]


@run
async def test_a_link_that_ends_is_made_again(pair, _):
    await pair.linked()
    await pair.b.peers.links[A].close()
    await eventually(lambda: B not in pair.a.peers.links)
    pair.a.later(6)                                         # the first pause is 5 s
    await eventually(lambda: len(pair.arrived) == 2 and pair.a.peers.rows()[0]["online"])


@run
async def test_unknown_late_and_twice_do_no_harm(pair, monkeypatch):
    await pair.linked()
    with pytest.raises(VpcError) as refused:
        await pair.a.peers.ask(B, "who", {})
    assert "unknown" in refused.value.msg

    async def slow(self, asker, args):
        await asyncio.sleep(0.3)
        return "late"
    monkeypatch.setattr(module.Answers, "page", slow)
    with pytest.raises(VpcError) as late:
        await pair.a.peers.ask(B, "page", {}, timeout=0.05)
    assert late.value.msg == "bravo does not answer."
    await asyncio.sleep(0.4)
    assert pair.a.peers.rows()[0]["online"] and not pair.a.peers.links[B].waiting

    taken = []

    async def bot():
        while True:
            if message := await pair.b.peers.wait(5):
                taken.append(message)
    listening = asyncio.ensure_future(bot())
    for _ in range(2):
        assert await pair.a.peers.ask(B, "yours", {"update": 12, "panel": None}) is True
    listening.cancel()
    assert taken == [{"from": "alfa", "op": "yours", "args": {"update": 12, "panel": None}}]


@run
async def test_a_changed_message_closes_the_link(pair, _):
    await pair.linked()
    link = pair.a.peers.links[B]
    await link.ws.send_str('{"n":99,"b":"{}","mac":"x"}')
    await eventually(lambda: A not in pair.b.peers.links)


@run
async def test_a_peer_whose_key_vpc_root_does_not_know_hears_nothing(pair, _):
    pair.b.root.answers["peer_key"] = VpcError("not_found", "no")
    async with aiohttp.ClientSession() as session, session.ws_connect(pair.a.peers.url(B)) as ws:
        await ws.send_str(peerwire.hello(A, "n" * 43))
        message = await ws.receive(timeout=5)
        assert message.type in (aiohttp.WSMsgType.CLOSE, aiohttp.WSMsgType.CLOSED)
    assert not pair.b.peers.links


@run
async def test_a_stranger_never_takes_the_place_of_a_link(pair, _):
    await pair.linked()
    old = pair.b.peers.links[A]
    async with aiohttp.ClientSession() as session, session.ws_connect(pair.a.peers.url(B)) as ws:
        await ws.send_str(peerwire.hello(A, "n" * 43))
        assert (await ws.receive(timeout=5)).type == aiohttp.WSMsgType.TEXT
        await ws.send_str('{"n":1,"b":"{\\"op\\":\\"card\\",\\"v\\":1}","mac":"wrong"}')
        assert (await ws.receive(timeout=5)).type in (aiohttp.WSMsgType.CLOSE, aiohttp.WSMsgType.CLOSED)
    assert pair.b.peers.links[A] is old and not old.closed


@run
async def test_two_silent_strangers_of_one_address_and_the_third_is_turned_away(pair, _):
    async with aiohttp.ClientSession() as session:
        quiet = [await session.ws_connect(pair.a.peers.url(B)) for _ in range(2)]
        await eventually(lambda: pair.b.peers.strangers.total() == 2)
        third = await session.ws_connect(pair.a.peers.url(B))
        closed = await third.receive(timeout=5)
        assert closed.data == 1013
        for ws in quiet:
            await ws.close()


@run
async def test_another_version_is_shown_on_both_sides(pair, monkeypatch):
    real = peerwire.hello
    monkeypatch.setattr(module.peerwire, "hello",
                        lambda host, nonce: real(host, nonce).replace('"v":1', '"v":2') if host == A else
                        real(host, nonce))
    await pair.b.peers.start()
    await pair.a.peers.start()
    await eventually(lambda: pair.a.peers.outdated and pair.b.peers.outdated)
    assert pair.b.peers.outdated == {A: "this"} and pair.a.peers.outdated == {B: "that"}


@run
async def test_silence_closes_the_link(pair, monkeypatch):
    monkeypatch.setattr(peerwire, "SILENT", 0.3)
    monkeypatch.setattr(peerwire, "PING", 30)               # nothing is sent, so both hear nothing
    await pair.a.peers.start()
    await eventually(lambda: pair.arrived)
    await eventually(lambda: B not in pair.a.peers.links and A not in pair.b.peers.links)


@run
async def test_off_ends_the_link(pair, monkeypatch):
    monkeypatch.setattr(peerwire, "PING", 0.05)
    await pair.linked()
    pair.b.off = True
    await eventually(lambda: B not in pair.a.peers.links and A not in pair.b.peers.links)


@run
async def test_a_pc_that_is_taken_off_hears_it_before_the_link_closes(pair, _):
    await pair.linked()
    gone = asyncio.ensure_future(pair.a.peers.farewell(B))
    pair.a.listed.clear()                       # the event `pcs` comes right behind the event `forget`
    pair.a.peers.reload()
    await gone
    assert pair.b.root.of("peer_gone") == [{"host": A, "keep": False}]
    assert B not in pair.a.peers.links and not pair.a.peers.dialers


@run
async def test_leave_tells_every_peer(pair, _):
    await pair.a.peers.start()                   # its dialer may be on the way: one link all the same
    await pair.a.peers.leave(False)
    assert pair.b.root.of("peer_gone") == [{"host": A, "keep": True}]
    assert len(pair.arrived) == 1


@run
async def test_leave_also_dials_a_peer_whose_call_it_would_wait_for(pair, _):
    await pair.b.peers.start()                   # b is the side that waits
    await pair.b.peers.leave(True)
    assert pair.a.root.of("peer_gone") == [{"host": B, "keep": False}]


@run
async def test_the_new_pc_asks_until_it_is_answered(pair, monkeypatch):
    monkeypatch.setattr(module.peerjoin, "EVERY", 0.02)
    pair.b.root.answers["peer_key"] = VpcError("not_found", "not joined yet")
    await pair.a.peers.start()
    asked = {"t": "join", "id": "0a0b0c0d", "card": "{}", "mac": "m"}
    pair.a.root.answers["peer_join_begin"] = {"message": asked}
    refusals = iter([{"t": "join_no", "code": "not_found", "msg": "?"}, {"t": "join_ok", "card": "{}", "mac": "m"}])
    pair.b.root.answers["peer_join"] = lambda fields: {"message": next(refusals)}
    pair.a.root.answers["peer_join_end"] = lambda fields: {
        "peer": {"name": "bravo", "host": B} if fields["message"]["t"] == "join_ok" else None}
    pair.a.peers.join(B)
    pair.a.peers.join(B)                          # sent again after each greeting: still one
    await eventually(lambda: pair.a.peers.joins[B].done())
    assert [f["message"] for f in pair.b.root.of("peer_join")] == [asked, asked]
    assert pair.b.root.of("peer_join")[0]["addr"] == "192.0.2.1"
    assert pair.b.root.of("log") == [{"ev": "join_try", "detail": {"code": "not_found"}}]


@run
async def test_joining_that_has_ended_asks_no_more(pair, monkeypatch):
    pair.a.root.answers["peer_join_begin"] = VpcError("not_found", "no")
    pair.b.root.answers["peer_key"] = VpcError("not_found", "no")
    await pair.a.peers.start()
    pair.a.peers.join(B)
    await eventually(lambda: pair.a.peers.joins[B].done())
    assert pair.a.peers.joins[B].result() is None and not pair.b.root.of("peer_join")


def test_without_a_list_of_its_own_nothing_is_dialled(tmp_path):
    """A working copy has the list of the repository; its PCs are never dialled from here."""
    app = App(str(tmp_path), "alfa", A)
    del app.config["pcs"]

    async def body():
        links = module.PeerLinks(app)
        await links.start()
        assert links.rows() == [] and not links.dialers
        await links.stop()
    asyncio.run(body())
