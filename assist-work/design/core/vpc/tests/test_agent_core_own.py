"""The core's own actions and topics, and the audit lines (contracts 16)."""
import asyncio
import json

from test_agent_core_topics import ev
from test_agent_core_world import World, eventually, in_world

from vpc.agent.context import VpcError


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
    assert (await w.browser()).ready["prefs"]["pins"] == ["mercy:wifi"]
    assert not w.root.lines()                               # said many times a minute: no line in the log


async def _done(ctx, args):
    return None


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
