"""The core's own actions and topics, and the audit lines (contracts 16)."""
import asyncio
import json
import re
import threading
from pathlib import Path

import pytest
from test_agent_core_topics import ev
from test_agent_core_world import World, eventually, in_world

from vpc.agent.context import VpcError
from vpc.agent.env import in_thread
from vpc.agent.session import WHILE_LOCKED


@in_world()
async def test_devices(w):
    phone = await w.browser("phone", unlocked=True)
    laptop = await w.browser("laptop", unlocked=True)
    for b, mine in ((phone, "phone"), (laptop, "laptop")):
        await b.ask("sub", topic="devices")
        data = (await b.until(ev(1)))["data"]
        assert data["browser_door"] is True
        assert [(row["id"], row["this"]) for row in data["rows"]] == [("phone", mine == "phone"),
                                                                     ("laptop", mine == "laptop")]


@in_world()
async def test_prefs_stay(w):
    b = await w.browser(unlocked=True)
    assert (await b.req("vpc.prefs.set", key="pins", value='["mercy:wifi"]'))["ok"]
    assert (await b.req("vpc.prefs.set", key="haptics", value="false"))["ok"]
    assert (await b.req("vpc.prefs.set", key="x", value="no json"))["code"] == "bad_args"
    await b.req("vpc.prefs.set", key="haptics", value="null")
    w.app.ctx.prefs["area"] = {"a": 1}                      # what an area keeps is written the same way
    with open(f"{w.dir}/prefs.json") as file:
        assert json.load(file) == {"pins": ["mercy:wifi"], "area": {"a": 1}}
    await w.restart()
    assert (await w.browser(unlocked=True)).ready["prefs"]["pins"] == ["mercy:wifi"]
    assert not w.root.lines()                               # said many times a minute: no line in the log


FREE = {"haptics": False, "files.awake": False}
KEPT = {"term.cmd.all": [{"name": "db", "text": "mysql -phunter2"}], "term.keys": {"first": ["text:hunter2"]},
        "search.recent": ["mercy apps:hunter2"], "files.both": True, "notify.forward": True,
        "a key of tomorrow": "hunter2"}


@pytest.mark.parametrize("came_by", ["telegram", "number", "password"])
def test_what_he_has_set_comes_after_the_unlock(came_by):
    @in_world()
    async def test(w):
        w.app.prefs.update(FREE | KEPT)
        device = "phone" if came_by == "telegram" else "laptop"
        if came_by == "password":                           # it may look, as in Telegram, but has never had the PIN
            w.root.answers["auth"] = lambda message: w.root.op_auth(message) | {
                "look_until": w.app.clock.now() + 30 * 86400}
        b, other = await w.browser(device), await w.browser(device)
        assert b.ready["prefs"] == FREE
        await b.ask("sub", topic="devices")
        assert "hunter2" not in json.dumps([b.ready, *b.seen]) and not [m for m in b.seen if m["t"] == "prefs"]
        assert (await b.ask("unlock", seal={}))["ok"]
        for one in (b, other):                              # the unlock is the device's
            assert (await one.kind("prefs"))["prefs"] == FREE | KEPT
        assert (await w.browser(device)).ready["prefs"] == FREE | KEPT
        w.root.unlocked.clear()
        w.root.event("locked", sid=b.ready["sid"], reason="idle")
        await b.kind("locked")
        assert (await w.browser(device)).ready["prefs"] == FREE
        await b.nothing(lambda m: m["t"] == "prefs", 0.1)
    test()


def test_the_page_keeps_the_same_while_locked():
    """What only one of the two lists has would stay on a locked page, or be missing there."""
    page = (Path(__file__).parents[1] / "web/src/core/net/state.ts").read_text("utf-8")
    mine = re.search(r"WHILE_LOCKED = new Set\(\[(.*?)\]\)", page)[1]
    assert sorted(re.findall(r"'([^']+)'", mine)) == sorted(WHILE_LOCKED) == sorted(FREE)


async def _done(ctx, args):
    return None


def test_one_browser_does_not_take_every_place():
    go = asyncio.Event()

    async def waits(ctx, args):
        await go.wait()

    @in_world(areas={"x": {"HANDLERS": {"net.ping": waits}}})
    async def test(w):
        b, other = await w.browser(), await w.browser()
        for number in range(33):
            await b.send(t="req", id=number, act="net.ping", args={"host": "x"})
        assert await b.until(lambda m: m["t"] == "res") == {
            "t": "res", "id": 32, "ok": False, "code": "busy", "msg": "Too much at once.", "extra": {}}
        await other.send(t="req", id=1, act="net.ping", args={"host": "x"})
        await eventually(lambda: len(other.session._running) == 1)
        go.set()
        for number in range(32):
            assert (await b.until(lambda m, n=number: m["t"] == "res" and m["id"] == n))["ok"]
        assert (await b.req("net.ping", host="x"))["ok"]            # and then there is room again
    test()


@in_world(areas={"x": {"HANDLERS": {act: _done for act in ("settings.set", "svc.user", "files.delete", "files.list",
                                                           "sound.volume", "clip.set")}}})
async def test_audit_lines(w):
    w.app.dispatch._need = _always
    b = await w.browser(unlocked=True)
    sid = b.ready["sid"]
    await b.req("settings.set", id="a", value="1")
    await b.req("svc.user", unit="x.service", op="restart")
    await b.req("files.delete", items=[f"/tmp/{n}" for n in range(9)], typed="y" * 250)
    await b.req("files.list", path="/", hidden=False, sort="name", desc=False, page=0)
    await b.req("sound.volume", kind="sink", ref="x", value=0.5)
    await b.req("clip.set", text="secret of the clipboard")
    await b.req("svc.user", unit="x.service", op="explode")
    assert w.root.lines() == [
        {"ev": "use", "sid": sid, "detail": {"act": "settings.set", "args": {"id": "a", "value": "1"}}},
        {"ev": "use", "sid": sid, "detail": {"act": "svc.user", "args": {"unit": "x.service", "op": "restart"}}},
        {"ev": "use", "sid": sid, "detail": {"act": "files.delete", "args": {
            "items": [f"/tmp/{n}" for n in range(5)], "typed": "y" * 200}}}]


async def _always(names):
    return None


@in_world(areas={"x": {"HANDLERS": {"svc.user": _done}}})
async def test_an_audit_line_that_does_not_arrive_costs_nothing(w):
    b = await w.browser(unlocked=True)
    w.root.answers["log"] = VpcError("failed", "no room")
    assert (await b.req("svc.user", unit="x", op="start"))["ok"]


def test_a_thread_is_waited_for_however_often_the_caller_is_cut():
    """What it holds must not be closed under it, also when a lock and then the end of the agent cut the caller."""
    go, ended = threading.Event(), []

    def work():
        assert go.wait(10)
        ended.append(True)

    async def run():
        waiting = asyncio.ensure_future(in_thread(work))
        for _ in range(2):
            await asyncio.sleep(0.05)
            waiting.cancel()
        await asyncio.sleep(0.05)
        assert not waiting.done()
        go.set()
        with pytest.raises(asyncio.CancelledError):
            await waiting
        assert ended
    asyncio.run(run())


def test_what_only_looks_ends_with_its_browser_and_a_change_is_finished():
    seen = {"looks": "", "change": ""}
    go = asyncio.Event()

    def handler(name):
        async def run(ctx, args):
            try:
                await go.wait()
                seen[name] = "done"
            except asyncio.CancelledError:
                seen[name] = "cancelled"
                raise
        return run

    async def run():
        handlers = {"files.stat": handler("looks"), "svc.user": handler("change")}
        async with World(areas={"x": {"HANDLERS": handlers}}) as w:
            b = await w.browser(unlocked=True)
            await b.send(t="req", id=1, act="files.stat", args={"path": "/"})
            await b.send(t="req", id=2, act="svc.user", args={"unit": "x", "op": "restart"})
            await eventually(lambda: len(b.session._running) == 2 and len(w.root.of("check")) == 2)
            await asyncio.sleep(0.05)
            b.ws._conn.transport.abort()
            await eventually(lambda: seen["looks"] == "cancelled")
            go.set()
            await eventually(lambda: seen["change"] == "done" and w.root.lines())
            assert w.root.lines()[0]["detail"]["act"] == "svc.user"
    asyncio.run(run())
