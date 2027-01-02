"""Changes with a way back: 60 s without Keep, a crash, Keep from an old socket, and what can go wrong."""
import asyncio
import json
import sys
import types

import pytest
from test_agent_core_world import World, eventually, in_world

# an area as P10 and P11 will write them, under a name that a restart finds again
fake = types.ModuleType("vpc.agent.areas.vpct_fake")
exec('''
from vpc.agent.context import VpcError
value = {"scale": 1.0}
broken = {"apply": 0, "restore": 0, "keep": 0}
kept = []

def fail(what):
    if broken[what]:
        broken[what] -= 1
        raise VpcError("failed", what + " went wrong")

async def restore(ctx, saved):
    fail("restore")
    value["scale"] = saved["scale"]

async def set_scale(ctx, args):
    async def save():
        return dict(value)
    async def apply():
        value["scale"] = args["value"]
        fail("apply")
    async def keep():
        fail("keep")
        kept.append(value["scale"])
    return {"change": await ctx.guard("rev-a", "Text size", 60, save, apply, restore, keep)}

HANDLERS = {"settings.set": set_scale}
''', fake.__dict__)


@pytest.fixture(autouse=True)
def area(monkeypatch):
    monkeypatch.setitem(sys.modules, fake.__name__, fake)
    fake.value["scale"] = 1.0
    fake.broken.update(apply=0, restore=0, keep=0)
    fake.kept.clear()


def change_test(function):
    def test():
        async def run():
            async with World(areas={"fake": fake}) as w:
                await function(w)
        asyncio.run(run())
    test.__name__ = function.__name__
    return test


async def begin(b) -> str:
    answer = await b.req("settings.set", id="a.text", value="1.5")
    fake.value["scale"] = 1.0 if answer["ok"] is False else fake.value["scale"]
    return answer["data"]["change"]["id"]


def state(name):
    return lambda m: m["t"] == "change" and m["change"]["state"] == name


@change_test
async def test_it_goes_back_after_60_s(w):
    b, other = await w.browser(unlocked=True), await w.browser("laptop", unlocked=True)
    answer = (await b.req("settings.set", id="a.text", value="1.5"))["data"]["change"]
    assert answer == {"id": answer["id"], "kind": "rev", "seconds": 60, "what": "Text size", "net": False,
                      "keep_act": "change.keep", "undo_act": "change.undo"}
    assert fake.value["scale"] == 1.0                                       # the answer goes out first
    w.later(1)
    for browser in (b, other):
        pending = (await browser.until(state("pending")))["change"]
        assert pending["id"] == answer["id"] and 58 <= pending["seconds_left"] <= 60
    assert fake.value["scale"] == "1.5"
    assert (await b.req("settings.set", id="a.text", value="2"))["code"] == "busy"
    w.later(30)
    late = await w.browser(unlocked=True)
    shown = (await late.until(state("pending")))["change"]
    assert 28 <= shown["seconds_left"] <= 30
    w.later(29)
    await asyncio.sleep(0.1)
    assert fake.value["scale"] == "1.5"
    w.later(2)
    for browser in (b, other, late):
        assert "msg" not in (await browser.until(state("reverted")))["change"]
    assert fake.value["scale"] == 1.0 and not w.app.state.get("changes")
    lines = w.root.lines()
    assert [(line["ev"], line["detail"].get("what")) for line in lines] == [
        ("use", None), ("change_reverted", "Text size")]
    assert "sid" not in lines[1]
    assert (await b.req("change.keep", id=answer["id"]))["code"] == "not_found"


@change_test
async def test_keep_works_over_the_socket_that_was_there_before(w):
    b = await w.browser(unlocked=True)
    number = await begin(b)
    assert (await b.req("change.keep", id=number))["code"] == "not_found"        # it does not hold yet
    w.later(1)
    await b.until(state("pending"))
    assert (await b.req("change.keep", id="another"))["code"] == "not_found"
    assert (await b.req("change.keep", id=number))["ok"]
    assert (await b.until(state("kept")))["change"]["id"] == number
    assert fake.kept == ["1.5"]
    w.later(100)
    await asyncio.sleep(0.1)
    assert fake.value["scale"] == "1.5"
    assert [line["ev"] for line in w.root.lines()] == ["use", "change_kept"]
    await w.restart()
    await asyncio.sleep(0.1)
    assert fake.value["scale"] == "1.5"
    b = await w.browser(unlocked=True)
    await begin(b)                                                          # the next one may come


@change_test
async def test_undo_at_once_also_before_it_holds(w):
    b = await w.browser(unlocked=True)
    number = await begin(b)
    assert (await b.req("change.undo", id=number))["ok"]
    await b.until(state("reverted"))
    w.later(5)
    await asyncio.sleep(0.1)
    assert fake.value["scale"] == 1.0
    number = await begin(b)
    w.later(1)
    await b.until(state("pending"))
    assert (await b.req("change.undo", id=number))["ok"]
    assert fake.value["scale"] == 1.0
    # his own tap: with his session, so that vpc-root does not tell the chat that it went back by itself
    assert [line["sid"] for line in w.root.lines() if line["ev"] == "change_reverted"] == [b.ready["sid"]] * 2


@change_test
async def test_keep_comes_too_late_once_the_way_back_runs(w):
    b = await w.browser(unlocked=True)
    number = await begin(b)
    w.later(1)
    await b.until(state("pending"))
    fake.broken["restore"] = 1
    w.later(60)                                                 # nobody has tapped Keep
    await eventually(lambda: not fake.broken["restore"])        # the first try has failed, the next is 10 s off
    assert (await b.req("change.keep", id=number))["code"] == "not_found"
    w.later(11)
    await b.until(state("reverted"))


@change_test
async def test_a_crash_goes_back_at_the_next_start(w):
    b = await w.browser(unlocked=True)
    await begin(b)
    w.later(1)
    await b.until(state("pending"))
    assert fake.value["scale"] == "1.5"
    with open(f"{w.dir}/agent-state.json") as file:
        noted, = json.load(file)["changes"].values()
    assert noted == {"what": "Text size", "restore": "vpc.agent.areas.vpct_fake:restore", "saved": {"scale": 1.0}}
    assert w._app().changes.busy()                  # also for the setup of an area: first the old one goes back
    await w.restart()
    await eventually(lambda: fake.value["scale"] == 1.0)
    await eventually(lambda: not w.app.state.get("changes") and not w.app.changes.busy())
    assert w.root.lines()[-1]["ev"] == "change_reverted"


@change_test
async def test_an_area_that_does_not_load_keeps_its_note(w):
    b = await w.browser(unlocked=True)
    await begin(b)
    w.later(1)
    await b.until(state("pending"))
    module = sys.modules.pop(fake.__name__)
    await w.restart()
    assert w.app.state["changes"] and not w.app.changes.busy()
    sys.modules[fake.__name__] = module
    await w.restart()
    await eventually(lambda: fake.value["scale"] == 1.0)


@change_test
async def test_what_goes_wrong(w):
    b = await w.browser(unlocked=True)
    fake.broken["apply"] = 1
    await begin(b)
    w.later(1)
    failed = (await b.until(state("failed")))["change"]
    assert failed["msg"] == "apply went wrong" and fake.value["scale"] == 1.0    # half done, and taken back
    # it is back, so no `code`; he saw it in the app, so with his session: vpc-root then sends no message
    assert w.root.lines()[-1] == {"ev": "change_reverted", "sid": b.ready["sid"], "detail": {"what": "Text size"}}
    fake.broken["keep"] = 1
    number = await begin(b)
    w.later(1)
    await b.until(state("pending"))
    answer = await b.req("change.keep", id=number)
    assert answer["code"] == "failed" and (await b.until(state("kept")))["change"]["msg"] == "keep went wrong"
    fake.value["scale"], fake.broken["restore"] = 1.0, 2
    await begin(b)
    await _minutes(w, b)
    await b.until(state("reverted"))
    assert fake.value["scale"] == 1.0
    fake.broken["restore"] = 100
    await begin(b)
    await _minutes(w, b)
    assert (await b.until(state("failed")))["change"]["msg"] == "restore went wrong"
    assert w.root.lines()[-1]["detail"] == {"what": "Text size", "code": "failed"}
    assert not w.app.changes.busy()


async def _minutes(w, b):
    """Until the change is due, and then for as long as the way back is tried."""
    w.later(1)
    await b.until(state("pending"))
    w.later(60)
    for _ in range(8):
        await asyncio.sleep(0.08)
        w.later(11)


@in_world()
async def test_a_way_back_that_a_crash_would_lose_is_refused(w):
    async def nothing(*_):
        return None
    with pytest.raises(TypeError):
        await w.app.ctx.guard("rev-a", "x", 60, nothing, nothing, nothing)
    with pytest.raises(ValueError):
        await w.app.ctx.guard("count", "x", 60, nothing, nothing, fake.restore)
    assert not w.app.changes.busy()
