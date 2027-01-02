"""Locking again without the 60 s: the end of the unlock, lock_all, off, a crash, a lock that fails, Face Guard."""
import asyncio
import json

from test_agent_core_relock import desk_test, quiet, watch
from test_agent_core_world import World, eventually

from vpc.agent import relock
from vpc.agent.context import VpcError


@desk_test
async def test_at_once_at_the_end_of_the_unlock(w, desk):
    for reason in ("idle", "revoked"):
        desk.calls.clear()
        b = await w.browser(unlocked=True)
        await watch(w, b)
        await b.signed("power.unlock")
        w.root.event("locked", sid=b.ready["sid"], reason=reason)
        await eventually(lambda: desk.calls == ["unlock", "lock"])
        assert w.clock_file.read_text() == "0"                  # no time had to pass
    # one device's end is not the other's
    desk.calls.clear()
    b, other = await w.browser(unlocked=True), await w.browser("laptop", unlocked=True)
    await watch(w, b), await watch(w, other)
    await b.signed("power.unlock")
    await other.signed("power.unlock")
    w.root.event("locked", sid=b.ready["sid"], reason="idle")
    await quiet(w, desk)
    w.root.event("locked", sid=other.ready["sid"], reason="idle")
    await eventually(lambda: "lock" in desk.calls)


@desk_test
async def test_at_once_with_lock_all_off_and_a_lost_vpc_root(w, desk):
    async def unlocked():
        desk.calls.clear()
        b = await w.browser(unlocked=True)
        await watch(w, b)
        await b.signed("power.unlock")
        await b.signed("guard.unlock")
        return b
    await unlocked()
    w.root.event("lock_all")
    await eventually(lambda: sorted(desk.calls[2:]) == ["guard lock", "lock"])
    b = await unlocked()
    await w.root.stop()
    await eventually(lambda: sorted(desk.calls[2:]) == ["guard lock", "lock"])
    assert await b.closed() == 1012
    await w.root.start()
    await eventually(lambda: w.app.root.up, 8)
    await unlocked()
    w.root.event("off")
    await eventually(lambda: sorted(desk.calls[2:]) == ["guard lock", "lock"])


@desk_test
async def test_at_the_next_start(w, desk):
    b = await w.browser(unlocked=True)
    await watch(w, b)
    await b.signed("power.unlock")
    await w.restart()
    await eventually(lambda: desk.calls == ["unlock", "lock"])
    await eventually(lambda: not w.app.state["open"])
    await w.restart()
    await quiet(w, desk)


@desk_test
async def test_a_crash_in_the_middle_of_the_unlock(w, desk):
    seen = []

    async def dies(ctx, args):
        seen.append(json.load(open(f"{w.dir}/agent-state.json"))["open"])
        desk.locked = False
        raise RuntimeError("the program ended here")
    w.app.areas.handlers["power.unlock"] = dies
    b = await w.browser(unlocked=True)
    await watch(w, b)
    assert (await b.signed("power.unlock"))["code"] == "failed"
    assert seen == [["power.unlock"]]                           # noted before anything was unlocked
    w.root.event("lock_all")
    await eventually(lambda: desk.locked)


@desk_test
async def test_a_lock_that_fails_is_tried_again(w, desk):
    b = await w.browser(unlocked=True)
    await b.signed("power.unlock")
    desk.lock_fails = 1
    w.root.event("lock_all")
    await eventually(lambda: desk.calls == ["unlock", "lock"])
    assert w.app.state["open"] == ["power.unlock"]
    await eventually(lambda: desk.locked, 4)
    await eventually(lambda: not w.app.state["open"])


@desk_test
async def test_a_lock_that_ends_late_does_not_forget_a_later_unlock(w, desk):
    b = await w.browser(unlocked=True)
    await b.signed("power.unlock")
    go = asyncio.Event()

    async def late(ctx, args):
        await desk.lock(ctx, args)
        await go.wait()
    w.app.areas.handlers["power.lock"] = late
    await b.send(t="req", id=98, act="power.lock", args={})
    await eventually(lambda: desk.locked)
    await b.send(t="root", id=99, body=json.dumps({"act": "power.unlock"}), sig="s")
    await quiet(w, desk)                                        # it waits its turn
    go.set()
    await eventually(lambda: desk.calls == ["unlock", "lock", "unlock"] and not desk.locked)
    await b.until(lambda m: m.get("id") == 99)
    assert w.app.state["open"] == ["power.unlock"]
    w.root.event("lock_all")
    await eventually(lambda: desk.locked)


@desk_test
async def test_a_lock_on_its_way_lets_a_new_unlock_stand(w, desk):
    b, other = await w.browser(unlocked=True), await w.browser("laptop", unlocked=True)
    await b.signed("power.unlock")
    started, go = asyncio.Event(), asyncio.Event()

    async def slow(ctx, args):
        started.set()
        await go.wait()
        return await desk.unlock(ctx, args)
    w.app.areas.handlers["power.unlock"] = slow
    await other.send(t="root", id=99, body=json.dumps({"act": "power.unlock"}), sig="s")
    await asyncio.wait_for(started.wait(), 5)
    w.root.event("locked", sid=b.ready["sid"], reason="idle")   # the first one's end, while the second unlocks
    await b.kind("locked")
    go.set()
    await other.until(lambda m: m.get("id") == 99)
    await quiet(w, desk)
    assert desk.calls == ["unlock", "unlock"] and not desk.locked


@desk_test
async def test_his_own_lock_ends_it(w, desk):
    b = await w.browser(unlocked=True)
    ws = await watch(w, b)
    await b.signed("power.unlock")
    assert (await b.req("power.lock"))["ok"] and not w.app.state["open"]
    desk.locked = False                                         # somebody at the PC has typed the password
    await ws.close()
    w.later(100)
    await quiet(w, desk)


@desk_test
async def test_after_a_log_out_nobody_is_locked_out(w, desk):
    b = await w.browser(unlocked=True)
    await b.signed("power.unlock")

    async def nobody():
        return False

    async def gone(ctx, args):
        desk.calls.append("lock")
        raise VpcError("not_supported", "Nobody is logged in.")
    w.app.areas.handlers["power.lock"] = gone
    before = relock.desktop
    relock.desktop = nobody
    try:
        w.root.event("lock_all")
        await eventually(lambda: "lock" in desk.calls and not w.app.state["open"])
    finally:
        relock.desktop = before


@desk_test
async def test_an_unlock_that_ended_while_the_handler_ran(w, desk):
    b = await w.browser(unlocked=True)
    go = asyncio.Event()

    async def slow(ctx, args):
        await go.wait()
        return await desk.unlock(ctx, args)
    w.app.areas.handlers["power.unlock"] = slow
    await b.send(t="root", id=99, body=json.dumps({"act": "power.unlock"}), sig="s")
    await eventually(lambda: w.root.of("act"))
    w.root.event("locked", sid=b.ready["sid"], reason="lock_all")
    await b.kind("locked")
    go.set()
    await eventually(lambda: desk.calls == ["unlock", "lock"])


@desk_test
async def test_face_guard_is_held_open_while_he_watches(w, desk):
    b = await w.browser(unlocked=True)
    ws = await watch(w, b)
    await b.signed("guard.unlock")
    w.later(1700)
    await quiet(w, desk)
    w.later(45)                                                 # a minute before the end
    await eventually(lambda: desk.calls == ["guard unlock"] * 2)
    await quiet(w, desk)
    w.later(1745)
    await eventually(lambda: desk.calls == ["guard unlock"] * 3)
    await ws.close()
    await eventually(lambda: w.app.ctx.active("screen") == 0)
    w.later(61)
    await eventually(lambda: desk.calls[3:] == ["guard lock"])
    w.later(3000)
    await quiet(w, desk)                                        # and never without him


def test_through_the_fixtures(tmp_path):
    """The end-to-end run answers these actions from files."""
    (tmp_path / "acts").mkdir()
    for act, data in (("power.unlock", {"changed": True}), ("power.lock", None), ("screen.open", {"ticket": "x"})):
        (tmp_path / "acts" / f"{act}.json").write_text(json.dumps(data))
    (tmp_path / "caps.json").write_text('{"face_guard": false}')

    async def run():
        async with World(fixtures=str(tmp_path)) as w:
            w.root.acts["power.unlock"] = {"allow": {"act": "power.unlock", "args": {}}}
            b = await w.browser(unlocked=True)
            await b.signed("power.unlock")
            w.root.event("lock_all")

            def log():
                with open(f"{w.dir}/acts.log") as file:
                    return [json.loads(line)["act"] for line in file]
            await eventually(lambda: log() == ["power.unlock", "power.lock"])
    asyncio.run(run())
