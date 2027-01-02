"""The first messages of a browser: handshake, refusals, what a stranger can reach and how little it costs."""
import asyncio

import aiohttp
import pytest
from test_agent_core_world import ORIGIN, World, eventually, in_world

from vpc.agent.context import VpcError
from vpc.agent.env import os_name, system
from vpc.agent.known import household
from vpc.common import registry


async def _caps_a(ctx):
    return {"wifi": True, "wake": ["girni"]}


async def _caps_b(ctx):
    return {"bluetooth": False, "sound_out": True}


async def _caps_broken(ctx):
    raise RuntimeError("no such thing")


@in_world(areas={"a": {"caps": _caps_a}, "b": {"caps": _caps_b}, "c": {"caps": _caps_broken}})
async def test_handshake(w):
    b = await w.visitor()
    assert b.hello == {"t": "hello", "v": 1, "pc": "mercy", "host": "pc.docketrun.in", "nonce": b.hello["nonce"]}
    await b.send(t="auth", device="phone", sig="sig", platform="android", init_data="tg", extra="dropped")
    ready = await b.kind("ready")
    asked, = w.root.of("auth")
    assert {k: asked[k] for k in ("nonce", "device", "sig", "platform", "init_data", "addr", "origin")} == {
        "nonce": b.hello["nonce"], "device": "phone", "sig": "sig", "platform": "android", "init_data": "tg",
        "addr": "203.0.113.9:5000", "origin": ORIGIN}
    assert "extra" not in asked
    assert set(ready) == {"t", "sid", "device", "unlocked_until", "methods", "pin_set", "root_pub", "pc", "pages",
                          "caps", "switches", "registry", "prefs", "build"}
    assert ready["pc"]["system"] == "linux" and ready["pc"]["os"] == os_name()
    assert ready["pages"] == list(registry.PAGES)
    assert ready["device"] == {"id": "phone", "label": "Ajay's phone", "door": "tg", "phone": True}
    assert ready["pc"]["caa"] is True and ready["pc"]["name"] == "mercy" and ready["build"] == "test.1"
    caps = ready["caps"]
    assert (caps["wifi"], caps["wake"], caps["bluetooth"], caps["sound_out"], caps["own"]) == (
        True, ["girni"], False, True, True)
    assert isinstance(caps["desktop"], bool)
    assert {entry["id"] for entry in ready["registry"]} >= {"vpc.prefs.set", "net.dns.set"}


def test_the_system_of_a_pc():
    assert [system(name) for name in ("win32", "linux", "linux2")] == ["windows", "linux", "linux"]


def test_ready_of_a_shared_pc():
    async def run():
        async with World(shared=True, pc="girni") as w:
            ready = (await w.browser()).ready
            levels = {entry["id"]: entry["level"] for entry in ready["registry"]}
            assert levels["net.dns.set"] == "D" and ready["caps"]["own"] is False and ready["pc"]["shared"] is True
    asyncio.run(run())


@in_world()
async def test_refusals_and_close_codes(w):
    b = await w.visitor()
    await b.send(t="auth", device="nobody", sig="s", platform="browser")
    refused = await b.kind("refused")
    assert refused["code"] == "unknown_device" and refused["msg"]
    assert await b.closed() == 4001

    w.root.answers["auth"] = VpcError("locked_out", "Try again later.", {"until": 5})
    b = await w.visitor()
    await b.send(t="auth", device="phone", sig="s", platform="browser")
    assert (await b.kind("refused"))["extra"] == {"until": 5}
    assert await b.closed() == 4003

    for text in ("nonsense", "[1]", '{"t":"req","id":1,"act":"vpc.prefs.set"}', '{"t":["auth"]}', "[" * 8000):
        b = await w.visitor()
        await b.ws.send_str(text)
        assert (await b.kind("refused"))["code"] == "bad_args"
        assert await b.closed() == 4001
    await eventually(lambda: not w.app.sessions and not w.app.server.strangers)


@in_world()
async def test_a_foreign_page_gets_nothing(w):
    for headers in ({}, {"Origin": "https://evil.example"}):
        for path in ("rpc", "term", "screen"):
            with pytest.raises(aiohttp.WSServerHandshakeError) as error:
                await w.http.ws_connect(f"http://agent/ws/{path}", headers=headers)
            assert error.value.status == 403
    assert not w.root.of("nonce")


@in_world()
async def test_at_most_8_kib_before_the_login(w):
    b = await w.visitor()
    await b.ws.send_str("x" * 9000)
    assert await b.closed() == 4009
    # a long message is not even gathered: the socket ends while most of it is still to come
    b = await w.visitor()
    b.ws._writer.transport.write(_head(3_000_000) + bytes(20_000))
    assert await b.closed() == 4009
    assert len(w.root.of("auth")) == 0
    # after it nearly 4 MiB are fine, and more are not
    b = await w.browser()
    assert (await b.req("vpc.prefs.set", key="x", value="y" * 4_190_000))["code"] == "locked"
    b.ws._writer.transport.write(_head(4 * 1024 * 1024 + 1))
    assert await b.closed() == 4009


def _head(length: int) -> bytes:
    """The start of one long text message."""
    return bytes([0x81, 0x80 | 127]) + length.to_bytes(8, "big") + bytes(4)


@in_world()
async def test_who_says_nothing_is_closed_after_10_s(w):
    b = await w.visitor()
    w.later(9)
    await b.nothing(lambda m: True, 0.2)
    w.later(2)
    assert await b.closed() == 4008
    ws = await w.socket("/ws/term")
    await ws.send_str('{"ticket":"wrong"}')
    assert (await ws.receive()).type == aiohttp.WSMsgType.CLOSE and ws.close_code == 4001


@in_world()
async def test_a_browser_that_waits_for_its_number_stays(w):
    w.root.answers["web_begin"] = {"req": "r1", "root_pub": "R", "nonce_p": "N"}
    w.root.answers["web_reveal"] = lambda m: {"req": "r1", "expires": w.app.clock.now() + 300}
    b = await w.visitor()
    await b.send(t="web_begin", pub="P", commit="C")
    assert await b.kind("web_challenge") == {"t": "web_challenge", "req": "r1", "root_pub": "R", "nonce_p": "N"}
    await b.send(t="web_reveal", req="r1", n_b="B", browser="chrome", os="linux", own=True)
    assert (await b.kind("web_wait"))["req"] == "r1"
    assert w.root.of("web_reveal")[0] | {"id": 0} == {
        "id": 0, "op": "web_reveal", "req": "r1", "n_b": "B", "browser": "chrome", "os": "linux", "own": True,
        "nonce": b.hello["nonce"], "addr": "203.0.113.9:5000", "origin": ORIGIN}
    w.later(200)
    await b.nothing(lambda m: True, 0.2)
    w.root.event("web_result", req="other", approved=True, device="x")
    w.root.event("web_result", req="r1", approved=True, device="laptop")
    assert await b.kind("web_result") == {"t": "web_result", "req": "r1", "approved": True, "device": "laptop"}
    await b.send(t="auth", device="laptop", sig="s", platform="browser")
    await b.kind("ready")
    assert w.root.of("auth")[0]["nonce"] == b.hello["nonce"]
    # one that was refused does not keep its place
    b = await w.visitor()
    await b.send(t="web_reveal", req="r1", n_b="B", browser="chrome", os="linux", own=True)
    await b.kind("web_wait")
    w.root.event("web_result", req="r1", approved=False, device=None)
    assert (await b.kind("web_result"))["approved"] is False
    w.later(11)
    assert await b.closed() == 4008


@in_world()
async def test_who_waits_for_his_number_starts_anew_when_vpc_root_was_restarted(w):
    w.root.answers["web_begin"] = {"req": "r1", "root_pub": "R", "nonce_p": "N"}
    b = await w.visitor()
    await b.send(t="web_begin", pub="P", commit="C")
    await b.kind("web_challenge")
    await w.root.stop()                         # its new start knows neither the request nor the number of this socket
    assert await b.closed() == 1012


@in_world()
async def test_pairing_and_login_on_one_socket(w):
    w.root.answers["pair"] = {"device": "phone", "root_pub": "R", "mac": "M"}
    b = await w.visitor()
    await b.send(t="pair", pub="P", label="Ajay's phone", platform="android", mac="m", init_data="tg")
    assert await b.kind("paired") == {"t": "paired", "device": "phone", "root_pub": "R", "mac": "M"}
    await b.send(t="auth", device="phone", sig="s", platform="android")
    await b.kind("ready")
    w.root.answers["pair"] = VpcError("refused", "wrong code, 2 tries left")
    b = await w.visitor()
    await b.send(t="pair", pub="P", label="x", platform="android", mac="m")
    assert (await b.kind("refused"))["msg"] == "wrong code, 2 tries left"


@in_world()
async def test_strangers_are_few(w):
    mine = [await w.visitor(addr=f"198.51.100.7:{n}") for n in range(8)]
    with pytest.raises(aiohttp.WSServerHandshakeError) as error:
        await w.socket(addr="198.51.100.7:99")
    assert error.value.status == 503
    others = [await w.visitor(addr=f"[2001:db8:{n % 23}::{n}]:1") for n in range(184)]
    # all places are taken: the oldest silent one of an address that holds the most makes room (contracts 29, line 4)
    await w.visitor(addr="192.0.2.1:1")
    await mine[0].closed()
    assert w.app.server.strangers.total() == 192
    # a login makes room, and so does somebody who leaves
    await mine[1].send(t="auth", device="phone", sig="s", platform="android")
    await mine[1].kind("ready")
    await others[0].close()
    await eventually(lambda: w.app.server.strangers.total() == 190)
    await w.visitor(addr="192.0.2.2:1")


@in_world()
async def test_500_silent_sockets_do_not_stay(w):
    refused = 0
    for n in range(500):
        try:
            await w.socket(addr=f"10.0.{n // 250}.{n % 250}:1")
        except aiohttp.WSServerHandshakeError:
            refused += 1
    assert refused == 0 and w.app.server.strangers.total() == 192       # each one over pushed out the oldest silent one
    w.later(11)
    await eventually(lambda: not w.app.server.strangers and not w.app.waiting)


@pytest.mark.parametrize("addr, house", [
    ("203.0.113.9:51234", "203.0.113.9"), ("[2001:db8:1:2:3::9]:443", "2001:db8:1:2::/64"),
    ("2001:db8:1:2::9", "2001:db8:1:2::/64"), ("203.0.113.9", "203.0.113.9"), ("", ""), ("junk", "junk")])
def test_household(addr, house):
    assert household(addr) == house
