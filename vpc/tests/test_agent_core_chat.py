"""The chat's socket (contracts 9), Lock everything and the ends of an unlock."""
import asyncio
import json
import os

from test_agent_core_world import eventually, in_world

from vpc.agent.context import Stream, Topic


async def _done(ctx, args):
    return None


async def _live(ctx, args):
    assert ctx.sid is None and args == {}
    return {"cpu": {"pct": 12.4, "temp_c": 41.2}, "mem": {"total": 32 * 10**9, "used": 15 * 10**9},
            "net": {"rx_bps": 210000.0, "tx_bps": 30000.0}}


async def _slow(ctx, args):
    return {"disks": [{"mount": "/boot", "total": 10, "used": 9}, {"mount": "/", "total": 1000, "used": 613}]}


async def _history(ctx, args):
    return {"rows": [{"time": 5, "down_mbps": 70}, {"time": 9, "down_mbps": 72}, {"time": 7, "down_mbps": 1}]}


async def chat(w, cmd, **args):
    reader, writer = await asyncio.open_unix_connection(f"{w.dir}/ctl.sock")
    writer.write(json.dumps({"cmd": cmd, "args": args}).encode() + b"\n")
    answer = json.loads(await asyncio.wait_for(reader.read(), 10))
    writer.close()
    return answer


FIGURES = {"system": {"TOPICS": {"live": Topic(1, _live), "slow": Topic(10, _slow)}},
           "network": {"HANDLERS": {"speed.history": _history, "speed.run": _done}}}


@in_world(areas=FIGURES)
async def test_status_with_nobody_there(w):
    w.app.door.links = 6
    assert await chat(w, "status") == {"ok": {
        "on": True, "links": 6, "host": "pc.docketrun.in", "cpu": 12, "ram_used": 14, "ram_total": 30, "disk_pct": 61,
        "temp_c": 41, "rx_bps": 210000, "tx_bps": 30000, "viewers": [], "change": None,
        "speed": {"time": 9, "down_mbps": 72}, "devices": 2, "browser_door": True}}
    assert await chat(w, "page") == {"ok": {"host": "pc.docketrun.in", "up": True}}
    b = await w.browser(unlocked=True)
    w.root.event("change", id="c", kind="count", state="pending", what="Restart", seconds_left=600)
    await b.kind("change")
    status = (await chat(w, "status"))["ok"]
    assert status["viewers"] == [{"label": "Ajay's phone", "door": "tg", "since": status["viewers"][0]["since"],
                                  "screen": False, "terminal": False}]
    assert status["change"]["id"] == "c"
    assert (await chat(w, "speed")) == {"ok": None}
    assert w.root.lines()[-1] == {"ev": "use", "detail": {"act": "speed.run", "args": {}}}


@in_world()
async def test_the_chat_when_parts_are_missing(w):
    status = (await chat(w, "status"))["ok"]
    assert status["on"] is True and status["cpu"] is None and status["speed"] is None and status["links"] == 0
    assert (await chat(w, "page"))["ok"]["up"] is False
    assert "error" in await chat(w, "speed")
    assert (await chat(w, "devices"))["ok"]["rows"][0]["id"] == "phone"
    for cmd, args in (("remove", {"device": "phone"}), ("remove_browsers", {}), ("lock_all", {}), ("off", {}),
                      ("deny_web", {"req": "r"}), ("close_door", {})):
        assert await chat(w, cmd, **args) == {"ok": True}
        assert w.root.of("admin")[-1] | {"id": 0} == {"id": 0, "op": "admin", "cmd": cmd, **args}
    asked = len(w.root.calls)
    for cmd, args in (("remove", {}), ("remove", {"device": 5}), ("on", {}), ("pair", {}), ("pin", {}), ("log", {})):
        assert "error" in await chat(w, cmd, **args)            # nothing here lets anybody in
    assert len(w.root.calls) == asked
    for raw in (b"nonsense\n", b"[]\n", b"\n", b'{"cmd": ["x"]}\n', b"x" * 100_000):
        reader, writer = await asyncio.open_unix_connection(f"{w.dir}/ctl.sock")
        try:
            writer.write(raw)
            answer = await asyncio.wait_for(reader.read(), 5)
            assert answer == b"" or "error" in json.loads(answer)
        except ConnectionError:
            pass
        writer.close()
    assert os.stat(f"{w.dir}/ctl.sock").st_mode & 0o777 == 0o600 == os.stat(f"{w.dir}/agent.sock").st_mode & 0o777
    await w.root.stop()
    await eventually(lambda: not w.app.root.up)
    assert "vpc-root" not in (await chat(w, "status")).get("ok", {})
    await w.root.start()


@in_world(areas={"x": {"TOPICS": {"pm2": Stream(lambda ctx, args, emit: asyncio.sleep(3600))}}})
async def test_lock_everything_and_the_ends_of_a_device(w):
    phone, laptop = await w.browser(unlocked=True), await w.browser("laptop", unlocked=True)
    await phone.ask("sub", topic="devices")
    w.root.unlocked.clear()
    w.root.event("lock_all")
    for b in (phone, laptop):
        assert (await b.kind("locked"))["reason"] == "lock_all"
        assert not b.session.unlocked and not b.session.subs and not b.ws.closed
    w.root.event("locked", sid=laptop.ready["sid"], reason="revoked")
    assert (await laptop.kind("locked"))["reason"] == "revoked"
    assert await laptop.closed() == 4001
    w.root.event("locked", sid="unknown", reason="idle")
    assert (await phone.req("vpc.prefs.set", key="a", value="1"))["code"] == "locked"


@in_world()
async def test_an_unlock_that_vpc_root_forgot_to_end(w):
    b, second = await w.browser(unlocked=True), await w.browser()
    await second.ask("unlock", seal={})
    assert b.session.until == second.session.until              # it belongs to the device
    w.later(700)
    w.root.unlocked["phone"] = w.app.clock.now() + 900          # he was active: it goes on
    w.later(300)
    await asyncio.sleep(0.2)
    assert b.session.unlocked
    w.later(700)
    assert (await b.kind("locked"))["reason"] == "expired"
