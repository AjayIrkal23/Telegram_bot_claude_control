"""Two things in the same moment: what vpc-root says in one piece keeps its order, and what ended while an unlock was
still under way does not leave the desktop open."""
import asyncio
import json

import pytest
from test_agent_core_relock import desk_test
from test_agent_core_sockets import ended, socket_test
from test_agent_core_world import eventually, in_world


def together(w, op: str, event: dict, data=None):
    """The answer of `op` and then an event, in one piece, as a PC that is busy delivers them."""
    real = data or getattr(w.root, f"op_{op}")

    def answer(message):
        given = real(message)
        w.root.answers.pop(op)
        lines = {"id": message["id"], "ok": True, "data": given}, event
        w.root._main.write(b"".join(json.dumps(line).encode() + b"\n" for line in lines))
        return given                            # a second time, which nobody waits for any more
    w.root.answers[op] = answer


@in_world()
async def test_a_lock_that_comes_with_an_answer_stands(w):
    b = await w.browser(unlocked=True)
    w.app.prefs["term.cmd.1"] = "typed by him"
    together(w, "check", {"event": "locked", "sid": b.ready["sid"], "reason": "idle"})
    await b.req("change.keep", id="x")
    assert (await b.kind("locked"))["reason"] == "idle"
    await b.nothing(lambda m: m["t"] == "prefs")                # they come with an unlock only
    assert not b.session.unlocked


@in_world()
async def test_a_lock_that_comes_with_the_login_reaches_it(w):
    w.app.prefs["term.cmd.1"] = "typed by him"
    w.root.unlocked["phone"] = w.app.clock.now() + 900
    together(w, "auth", {"event": "lock_all"})
    b = await w.browser()
    assert b.ready["unlocked_until"] is None and b.ready["prefs"] == {} and not b.session.unlocked


@in_world()
async def test_a_device_removed_in_the_moment_of_its_login_does_not_stay(w):
    def auth(message):
        return w.root.op_auth(message) | {"sid": "sid0"}
    together(w, "auth", {"event": "locked", "sid": "sid0", "reason": "revoked"}, auth)
    b = await w.visitor()
    await b.send(t="auth", device="phone", sig="s", platform="android")
    assert await b.closed() == 4001
    await eventually(lambda: not w.app.sessions)


@in_world()
async def test_a_number_that_he_types_while_the_page_comes_back(w):
    together(w, "web_resume", {"event": "web_result", "req": "r1", "approved": True, "device": "laptop"},
             lambda message: {"req": "r1", "expires": w.app.clock.now() + 300})
    b = await w.visitor()
    await b.send(t="web_resume", req="r1", sig="S")
    assert (await b.kind("web_result"))["approved"] is True


@pytest.mark.parametrize("when", ["before the lock", "after the lock"])
def test_a_ticket_does_not_outlive_the_lock(when):
    """One that was given just before does not work after the next unlock, one that comes late does not work at all."""
    @socket_test
    async def test(w, area):
        b, go_on = await w.browser(unlocked=True), asyncio.Event()

        async def attach(ctx, args):
            if when == "after the lock":
                await go_on.wait()
            return await area.attach(ctx, args)
        w.app.areas.handlers["term.attach"] = attach
        await b.send(t="req", id=1, act="term.attach", args={"id": "t1", "cols": 80, "rows": 24})
        await eventually(lambda: w.root.of("check"))
        if when == "before the lock":
            await eventually(lambda: w.app.sockets._tickets)
        w.root.unlocked.clear()
        w.root.event("lock_all")
        await b.kind("locked")
        go_on.set()
        given = (await b.until(lambda m: m["t"] == "res"))["data"]["ticket"]
        if when == "before the lock":
            await b.ask("unlock", seal={})
        ws = await w.socket("/ws/term")
        await ws.send_str(json.dumps({"ticket": given}))
        assert await ended(ws) == 4001 and not area.ctx
    test()


@pytest.mark.parametrize("ends, back", [("lock_all", True), ("locked", True), ("lock_all", False)])
def test_an_unlock_whose_browser_was_lost_before_the_lock(ends, back):
    """The phone changes its network while the desktop unlocks, comes back or not, and then everything is locked."""
    @desk_test
    async def test(w, desk):
        go_on = asyncio.Event()

        async def slow(ctx, args):
            desk.calls.append("asked")
            await go_on.wait()
            return await desk.unlock(ctx, args)
        w.app.areas.handlers["power.unlock"] = slow
        b = await w.browser(unlocked=True)
        await b.send(t="root", id=1, body=json.dumps({"act": "power.unlock", "args": {}}), sig="s")
        await eventually(lambda: desk.calls)
        await b.close()
        await eventually(lambda: not w.app.sessions)
        if back:
            b = await w.browser(unlocked=True)
        w.root.unlocked.clear()
        w.root.event(ends, **({"sid": b.ready["sid"], "reason": "idle"} if ends == "locked" else {}))
        await (b.kind("locked") if back else w.app.root.call("hello"))      # its answer comes after the event
        go_on.set()
        await eventually(lambda: desk.calls == ["asked", "unlock", "lock"] and desk.locked)
        assert not w.app.state["open"]
    test()


@desk_test
async def test_an_unlock_that_waits_while_everything_is_locked_does_not_run(w, desk):
    b, other = await w.browser(unlocked=True), await w.browser("laptop", unlocked=True)
    async with w.app.relock._turns["power.unlock"]:             # something with the desktop is under way
        for one in (b, other):
            await one.send(t="root", id=1, body=json.dumps({"act": "power.unlock", "args": {}}), sig="s")
        await eventually(lambda: len(w.root.of("act")) == 2)
        await asyncio.sleep(0.05)
        w.root.unlocked.clear()
        w.root.event("lock_all")
        await b.kind("locked")
    for one in (b, other):
        assert (await one.until(lambda m: m["t"] == "res"))["code"] == "locked"
    assert desk.calls == [] and desk.locked and not w.app.state.get("open")


@desk_test
async def test_an_unlock_whose_browser_was_only_lost_stays_for_60_s(w, desk):
    b = await w.browser(unlocked=True)
    await b.send(t="root", id=1, body=json.dumps({"act": "power.unlock", "args": {}}), sig="s")
    await b.close()
    await eventually(lambda: not w.app.sessions and not desk.locked)
    await w.browser(unlocked=True)                              # he is back
    w.later(600)
    await asyncio.sleep(0.1)
    assert not desk.locked
