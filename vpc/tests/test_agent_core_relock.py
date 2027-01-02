"""What the app unlocked it locks again (contracts 7): when he leaves, and never when nothing was changed."""
import asyncio
import json

from test_agent_core_world import World, eventually

from vpc.agent.context import VpcError


class Desk:
    """The handlers of P9 and P11, and the screen of P5."""

    def __init__(self, clock=lambda: 0):
        self.locked, self.guard_locked = True, True
        self.calls: list[str] = []
        self.answer: dict | Exception | None = None
        self.lock_fails = 0
        self.now = clock

    async def unlock(self, ctx, args):
        self.calls.append("unlock")
        if isinstance(self.answer, Exception):
            raise self.answer
        changed, self.locked = self.locked, False
        return {"changed": changed}

    async def lock(self, ctx, args):
        self.calls.append("lock")
        if self.lock_fails:
            self.lock_fails -= 1
            raise VpcError("failed", "D-Bus does not answer")
        self.locked = True

    async def guard_unlock(self, ctx, args):
        self.calls.append("guard unlock")
        changed, self.guard_locked = self.guard_locked, False
        return {"changed": changed, "until": self.now() + 1800}

    async def guard_lock(self, ctx, args):
        self.calls.append("guard lock")
        self.guard_locked = True

    async def open(self, ctx, args):
        return {"ticket": ctx.ticket("screen", {})}

    async def screen(self, ctx, ws, params):
        await ws.send_str('{"t":"video"}')
        async for message in ws:
            ctx.paused(json.loads(message.data)["t"] == "pause")

    def area(self):
        async def caps(ctx):
            return {"face_guard": True}
        return {"HANDLERS": {"power.unlock": self.unlock, "power.lock": self.lock, "guard.unlock": self.guard_unlock,
                             "guard.lock": self.guard_lock, "screen.open": self.open},
                "SOCKETS": {"screen": self.screen}, "caps": caps}


def desk_test(function):
    def test():
        async def run():
            desk = Desk()
            async with World(areas={"x": desk.area()}) as w:
                desk.now = w.app.clock.now
                ready(w)
                await function(w, desk)
        asyncio.run(run())
    test.__name__ = function.__name__
    return test


def ready(w):
    async def ask_caps():
        w.app.dispatch.caps = {"desktop": True, "face_guard": True}
        return w.app.dispatch.caps
    w.app.dispatch.ask_caps = ask_caps
    for act in ("power.unlock", "guard.unlock"):
        w.root.acts[act] = {"allow": {"act": act, "args": {}}}


async def watch(w, b):
    answer = await b.req("screen.open", monitor="DP-4", codecs=["jpeg"], maxw=1280, fps=30, kbit=1500, audio=False,
                         rtc=False)
    ws = await w.socket("/ws/screen")
    await ws.send_str(json.dumps({"ticket": answer["data"]["ticket"]}))
    await ws.receive()
    return ws


async def quiet(w, desk, seconds=0.12):
    before = list(desk.calls)
    await asyncio.sleep(seconds)
    assert desk.calls == before


@desk_test
async def test_60_s_after_the_last_screen(w, desk):
    b = await w.browser(unlocked=True)
    one, two = await watch(w, b), await watch(w, b)
    assert (await b.signed("power.unlock"))["data"] == {"changed": True}
    assert json.load(open(f"{w.dir}/agent-state.json"))["open"] == ["power.unlock"]
    await one.close()
    w.later(100)
    await quiet(w, desk)                                        # the second one still runs
    await two.send_str('{"t":"pause"}')                         # hidden counts as closed
    await asyncio.sleep(0.05)
    w.later(59)
    await quiet(w, desk)
    await two.send_str('{"t":"resume"}')                        # back in time: the countdown stops
    await asyncio.sleep(0.05)
    w.later(59)
    await quiet(w, desk)
    await two.close()
    await eventually(lambda: w.app.ctx.active("screen") == 0)
    w.later(58)
    await quiet(w, desk)
    w.later(3)
    await eventually(lambda: desk.locked)
    await eventually(lambda: not w.app.state["open"])
    assert desk.calls == ["unlock", "lock"] and not b.ws.closed
    def lines():
        return [line for line in w.root.lines() if line["detail"].get("act") == "power.lock"]
    await eventually(lines)                                     # the audit line is sent after the lock has happened
    assert lines() == [{"ev": "use", "detail": {"act": "power.lock", "args": {}}}]
    w.later(500)
    await quiet(w, desk)                                        # once is enough


@desk_test
async def test_a_device_that_watched_no_screen(w, desk):
    b, second = await w.browser(unlocked=True), await w.browser(unlocked=True)
    await b.signed("power.unlock")
    w.later(1000)
    await quiet(w, desk)
    await b.close()
    w.later(100)
    await quiet(w, desk)                                        # it has another connection
    await second.close()
    await eventually(lambda: not w.app.sessions)
    w.later(30)
    await quiet(w, desk)
    await w.browser(unlocked=True)                              # it came back in time
    w.later(100)
    await quiet(w, desk)


@desk_test
async def test_nothing_changed_nothing_locked(w, desk):
    desk.locked = False                                         # somebody sits there
    b = await w.browser(unlocked=True)
    ws = await watch(w, b)
    assert (await b.signed("power.unlock"))["data"] == {"changed": False}
    desk.answer = VpcError("not_supported", "Nobody is logged in.")
    assert (await b.signed("power.unlock"))["code"] == "not_supported"
    await ws.close()
    w.later(100)
    await quiet(w, desk)
    w.root.event("lock_all")
    await b.kind("locked")
    await quiet(w, desk)
    await w.restart()
    await quiet(w, desk)
    assert "lock" not in desk.calls
