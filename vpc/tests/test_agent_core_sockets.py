"""/ws/term and /ws/screen: tickets, the end of the unlock, a browser that vanishes."""
import asyncio
import json

import aiohttp
from test_agent_core_world import World, eventually

from vpc.agent import outbox


class Area:
    """A terminal and a screen as P8 and P5 will write them: each holds something that must not stay behind."""

    def __init__(self):
        self.got, self.held, self.released, self.ctx = [], 0, [], []

    async def attach(self, ctx, args):
        return {"ticket": ctx.ticket("term", {"id": args["id"]})}

    async def open(self, ctx, args):
        return {"ticket": ctx.ticket("screen", {"monitor": args["monitor"]})}

    async def serve(self, ctx, ws, params):
        self.held += 1
        self.ctx.append(ctx)
        ctx.on_lock(lambda: self.released.append("now"))

        async def later():
            self.released.append("later")
        ctx.on_lock(later)
        try:
            await ws.send_str(json.dumps({"t": "ok", **params}))
            async for message in ws:
                self.got.append(message.data)
                if message.data == "end":
                    return
                if message.data == "break":
                    raise RuntimeError("inside")
                if message.data == "stuck":
                    await asyncio.sleep(3600)
        finally:
            self.held -= 1

    def area(self):
        return {"HANDLERS": {"term.attach": self.attach, "screen.open": self.open},
                "SOCKETS": {"term": self.serve, "screen": self.serve}, "caps": _desktop}


async def _desktop(ctx):
    return {}


def socket_test(function):
    def test():
        async def run():
            area = Area()
            async with World(areas={"x": area.area()}) as w:
                w.app.dispatch.ask_caps = _always(w)
                await function(w, area)
        asyncio.run(run())
    test.__name__ = function.__name__
    return test


def _always(w):
    async def caps():
        w.app.dispatch.caps = {"desktop": True, "own": True}
        return w.app.dispatch.caps
    return caps


async def ticket(b, kind="term") -> str:
    if kind == "term":
        answer = await b.req("term.attach", id="t1", cols=80, rows=24)
    else:
        answer = await b.req("screen.open", monitor="DP-4", codecs=["jpeg"], maxw=1280, fps=30, kbit=1500, audio=False,
                             rtc=False)
    return answer["data"]["ticket"]


async def opened(w, b, kind="term"):
    ws = await w.socket(f"/ws/{kind}")
    await ws.send_str(json.dumps({"ticket": await ticket(b, kind)}))
    assert json.loads((await ws.receive()).data)["t"] == "ok"
    return ws


async def ended(ws) -> int:
    while (await asyncio.wait_for(ws.receive(), 5)).type in (aiohttp.WSMsgType.TEXT, aiohttp.WSMsgType.BINARY):
        pass
    return ws.close_code


@socket_test
async def test_a_ticket_works_once_for_its_socket_and_for_30_s(w, area):
    b = await w.browser(unlocked=True)
    good = await ticket(b)
    ws = await w.socket("/ws/term")
    await ws.send_str(json.dumps({"ticket": good}))
    assert json.loads((await ws.receive()).data) == {"t": "ok", "id": "t1"}
    for text in (json.dumps({"ticket": good}), json.dumps({"ticket": await ticket(b, "screen")}), "[]", "x",
                 '{"ticket": ["a"]}'):
        again = await w.socket("/ws/term")
        await again.send_str(text)
        assert await ended(again) == 4001
    late = await ticket(b)
    w.later(31)
    again = await w.socket("/ws/term")
    await again.send_str(json.dumps({"ticket": late}))
    assert await ended(again) == 4001
    await eventually(lambda: area.held == 1 and w.app.server.strangers.total() == 0)
    assert w.app.ctx.active("term") == 1 and w.app.ctx.active("screen") == 0
    await ws.send_str("end")
    assert await ended(ws) == 1000
    await eventually(lambda: w.app.ctx.active("term") == 0)


@socket_test
async def test_the_end_of_the_unlock_ends_them(w, area):
    b = await w.browser(unlocked=True)
    other = await w.browser("laptop", unlocked=True)
    term, screen, stays = await opened(w, b), await opened(w, b, "screen"), await opened(w, other)
    await screen.send_str("stuck")                              # its handler waits for something else
    unused = await ticket(b)
    w.root.unlocked.pop("phone")
    w.root.event("locked", sid=b.ready["sid"], reason="expired")
    assert await ended(term) == 4001 and await ended(screen) == 4001
    assert area.released.count("now") == 2 and area.released.count("later") == 2
    assert area.held == 1 and not stays.closed and not b.ws.closed
    ws = await w.socket("/ws/term")
    await ws.send_str(json.dumps({"ticket": unused}))
    assert await ended(ws) == 4001
    assert (await b.req("term.attach", id="t1", cols=80, rows=24))["code"] == "locked"


@socket_test
async def test_a_browser_that_vanishes_leaves_nothing(w, area):
    b = await w.browser(unlocked=True)
    screen = await opened(w, b, "screen")
    await screen.send_str("stuck")
    await eventually(lambda: "stuck" in area.got)
    screen._conn.transport.abort()
    await eventually(lambda: area.held == 0 and w.app.ctx.active("screen") == 0)
    # the rpc socket goes: the others of this browser cannot be locked any more, so they end too
    term = await opened(w, b)
    b.ws._conn.transport.abort()
    await ended(term)
    await eventually(lambda: area.held == 0)


@socket_test
async def test_a_slow_browser_does_not_hold_up_the_release(w, area):
    """vpc-root has gone, and with it every unlock. The browser does not even read that."""
    b = await w.browser(unlocked=True)
    await opened(w, b, "screen")
    b.ws._conn.protocol.pause_reading()
    for _ in range(10):
        w.app.broadcast({"t": "toast", "kind": "info", "text": "x" * 100_000})
    await w.root.stop()
    await eventually(lambda: area.held == 0 and "now" in area.released, 1)
    await w.root.start()


@socket_test
async def test_a_handler_that_breaks(w, area):
    b = await w.browser(unlocked=True)
    ws = await opened(w, b)
    await ws.send_str("break")
    error = json.loads((await ws.receive()).data)
    assert error["t"] == "error" and error["code"] == "failed" and "inside" not in error["msg"]
    assert await ended(ws) == 1000
    assert (await b.req("vpc.prefs.set", key="a", value="1"))["ok"]


@socket_test
async def test_keys_and_pointer_are_use_and_the_rest_is_not(w, area):
    b = await w.browser(unlocked=True)
    term, screen = await opened(w, b), await opened(w, b, "screen")

    async def sent(ws, data) -> int:
        w.later(6)
        before = len(w.root.of("active"))
        await (ws.send_bytes(data) if isinstance(data, bytes) else ws.send_str(data))
        await asyncio.sleep(0.05)
        return len(w.root.of("active")) - before
    assert await sent(term, b"ls\r") == 1
    assert await sent(term, '{"t":"ack","n":5}') == 0
    assert await sent(term, '{"t":"resize","cols":80,"rows":24}') == 0
    # what the terminal of the page answers by itself, for example when tmux greets it after each new connection
    for answer in (b"\x1b[?1;2c", b"\x1b[>0;276;0c", b"\x1bP>|xterm.js(6.1.0)\x1b\\", b"\x1b[I", b"\x1b[O",
                   b"\x1b[24;80R", b"\x1b[0n", b"\x1b[?997;1n", b"\x1b[?2026;2$y", b"\x1b[8;24;80t", b"\x1b[?0u",
                   b"\x1b]11;rgb:0b0b/1a1a/3f3f\x1b\\", b"\x1b]10;rgb:ffff/ffff/ffff\x07", b"\x1b[?1;2c\x1b[>0;276;0c"):
        assert await sent(term, answer) == 0, answer
    for key in (b"\x1b", b"\x1b[A", b"\x1b[Z", b"\x1b[15~", b"\x1b[97;5u", b"\x1b[<35;10;5M", b"\x1b]", b"\x1bP",
                b"\x03", b"\x1b[200~\x1b[I\x1b[201~", b"\x1b[Ix"):
        assert await sent(term, key) == 1, key
    assert await sent(screen, '{"t":"mv","x":0.5,"y":0.5}') == 1
    assert await sent(screen, '{"t":"key","code":"KeyA","down":true}') == 1
    assert await sent(screen, '{"t":"ack","seq":5}') == 0
    assert await sent(screen, '{"t":"ping"}') == 0


@socket_test
async def test_a_paused_screen_does_not_count(w, area):
    b = await w.browser(unlocked=True)
    await opened(w, b, "screen")
    await opened(w, b, "screen")
    assert w.app.ctx.active("screen") == 2
    area.ctx[0].paused(True)
    assert w.app.ctx.active("screen") == 1 and area.ctx[1].active("screen") == 1
    area.ctx[0].paused(False)
    assert w.app.ctx.active("screen") == 2


def test_who_answers_no_ping_is_cut(monkeypatch):
    assert outbox.PING == 20
    monkeypatch.setattr(outbox, "PING", 0.4)

    async def run():
        area = Area()
        async with World(areas={"x": area.area()}) as w:
            b = await w.browser(unlocked=True)
            ws = await w.socket("/ws/term", autoping=False)
            await ws.send_str(json.dumps({"ticket": await ticket(b)}))
            await eventually(lambda: area.held == 1)
            await asyncio.wait_for(b.nothing(lambda m: True, 1.2), 3)      # this one answers its pings
            await eventually(lambda: area.held == 0)
            assert not b.ws.closed
    asyncio.run(run())
