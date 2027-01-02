"""What ends too late or grows too large: nothing stays open because of it, and nobody hears what he may not."""
import asyncio
import sys
import types

import pytest
from test_agent_core_relock import desk_test, quiet, watch
from test_agent_core_world import eventually, in_world

from vpc.agent import dispatch
from vpc.agent.context import VpcError


def test_an_unlock_that_took_too_long_is_locked_again(monkeypatch):
    """The desktop is open, though the handler never came back to say so."""
    monkeypatch.setattr(dispatch, "LIMIT", 0.3)

    @desk_test
    async def test(w, desk):
        async def hangs(ctx, args):
            await desk.unlock(ctx, args)
            await asyncio.sleep(3600)
        w.app.areas.handlers["power.unlock"] = hangs
        b = await w.browser(unlocked=True)
        assert (await b.signed("power.unlock"))["code"] == "timeout"
        assert not desk.locked and w.app.state["open"] == ["power.unlock"]
        w.root.event("lock_all")
        await eventually(lambda: desk.locked and not w.app.state["open"])
    test()


@desk_test
async def test_face_guard_is_not_put_off_after_he_has_locked_it(w, desk):
    b, go_on = await w.browser(unlocked=True), asyncio.Event()
    await watch(w, b)
    await b.signed("guard.unlock")

    async def slow(ctx, args):
        await desk.guard_lock(ctx, args)
        await go_on.wait()
    w.app.areas.handlers["guard.lock"] = slow
    entry = w.app.relock.open["guard.unlock"]
    await b.send(t="req", id=50, act="guard.lock", args={})
    await eventually(lambda: desk.guard_locked)
    w.later(1750)                                               # it would soon lock by itself: that is to be put off
    await eventually(lambda: entry.renewing)
    go_on.set()
    assert (await b.until(lambda m: m.get("id") == 50))["ok"]
    await quiet(w, desk)
    assert desk.guard_locked and desk.calls == ["guard unlock", "guard lock"] and not w.app.state["open"]


@in_world()
async def test_only_a_function_of_the_agent_takes_a_change_back(w):
    ran = []
    sys.modules["vpct_outside"] = types.SimpleNamespace(restore=lambda ctx, saved: ran.append(saved))
    try:
        w.app.state["changes"] = {"c1": {"what": "x", "restore": "vpct_outside:restore", "saved": 1}}
        await w.restart()
        await eventually(lambda: not w.app.changes.busy())
        assert not ran and "c1" in w.app.state["changes"]
    finally:
        del sys.modules["vpct_outside"]


@in_world()
async def test_a_locked_phone_hears_of_no_job(w):
    phone, laptop = await w.browser(), await w.browser("laptop", unlocked=True)

    async def work(job):
        job.update(line="/home/mercy/private")
        await asyncio.sleep(3600)
    w.app.ctx.jobs.start("Copy private", work)
    assert (await laptop.kind("job"))["job"]["line"] == "/home/mercy/private"
    await phone.nothing(lambda m: m["t"] == "job")


@in_world()
async def test_at_most_16_jobs_run(w):
    jobs = [w.app.ctx.jobs.start(str(n), lambda job: asyncio.sleep(3600)) for n in range(16)]
    with pytest.raises(VpcError) as error:
        w.app.ctx.jobs.start("one more", lambda job: asyncio.sleep(3600))
    assert error.value.code == "busy"
    await asyncio.sleep(0)                      # they begin: before that no browser knows of them
    w.app.jobs.cancel(jobs[0]["id"])
    await eventually(lambda: jobs[0]["state"] == "cancelled")
    w.app.ctx.jobs.start("one more", lambda job: asyncio.sleep(3600))


async def _much(ctx, args):
    return "x" * 9_000_000


@in_world(areas={"x": {"HANDLERS": {"net.ping": _much}}})
async def test_an_answer_that_is_too_long_says_so(w):
    b = await w.browser(max_msg_size=0)
    answer = await b.req("net.ping", host="x")
    assert (answer["code"], answer["msg"]) == ("failed", "This answer is too long to send.")
