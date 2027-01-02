"""Messages after the login: levels, signed actions, what counts as use, and the end of vpc-root or the browser."""
import json

import aiohttp
import pytest
from test_agent_core_world import eventually, in_world

from vpc.agent.context import Topic, VpcError


async def _echo(ctx, args):
    return {"args": args, "act": ctx.act, "device": ctx.device, "door": ctx.door, "unlocked": ctx.unlocked}


async def _breaks(ctx, args):
    raise RuntimeError("secret text of the inside")


async def _says_no(ctx, args):
    raise VpcError("refused", "Not this one.", {"why": "x"})


ACTIONS = {"net.ping": _echo, "files.list": _echo, "power.screen_on": _echo, "power.wake": _echo, "bt.scan": _breaks,
           "clip.get": _says_no}


async def _has(ctx):
    return {"desktop_is_not_mine": True}


@in_world(areas={"x": {"HANDLERS": ACTIONS}})
async def test_levels(w):
    b = await w.browser()
    assert (await b.req("no.such.thing"))["code"] == "unknown_action"
    assert (await b.ask("req", act=["x"], args={}))["code"] == "unknown_action"
    assert (await b.req("net.wifi.radio", on=True))["code"] == "need_signed"
    assert (await b.req("vpc.audit", limit=5))["code"] == "need_signed"             # L, but vpc-root's
    assert (await b.req("power.unlock"))["code"] == "need_signed"                   # the agent's, but D
    answer = await b.req("net.ping", host="example.org")
    assert answer["ok"] and answer["data"]["args"] == {"host": "example.org"} and answer["data"]["device"] == "phone"
    assert not w.root.of("check")                                                   # L in Telegram needs no unlock
    assert (await b.req("files.list", path="/", hidden=False, sort="name", desc=False, page=0))["code"] == "locked"
    w.root.pin_set = False
    assert (await b.req("clip.get"))["code"] == "need_pin_setup"
    w.root.pin_set = True
    await b.ask("unlock", seal={"epk": "e"})
    answer = await b.req("files.list", path="/", hidden=False, sort="name", desc=False, page=0)
    assert answer["ok"] and answer["data"]["unlocked"] is True
    outside = await b.req("files.list", path="/../etc", hidden=False, sort="name", desc=False, page=0)
    assert outside["code"] == "bad_args"
    assert (await b.req("net.ping", host="x", more=1))["code"] == "bad_args"
    assert (await b.req("power.wake", name="girni"))["code"] == "not_supported"     # needs `wake`
    refused = await b.req("clip.get")
    assert refused == {"t": "res", "id": b.number, "ok": False, "code": "refused", "msg": "Not this one.",
                       "extra": {"why": "x"}}
    broken = await b.req("bt.scan", on=True)
    assert broken["code"] in ("failed", "not_supported") and "secret" not in broken["msg"]
    assert (await b.req("term.folders"))["code"] == "not_supported"                 # its area is not there


@in_world(areas={"x": {"HANDLERS": ACTIONS}})
async def test_a_browser_sees_nothing_before_the_unlock(w):
    b = await w.browser("laptop")
    assert (await b.req("net.ping", host="x"))["code"] == "locked"
    assert (await b.ask("sub", topic="devices"))["code"] == "locked"
    w.app.broadcast({"t": "toast", "kind": "info", "text": "hello"})
    await b.nothing(lambda m: m["t"] == "toast", 0.2)
    await b.ask("unlock", seal={})
    assert (await b.req("net.ping", host="x"))["ok"]


@in_world(areas={"x": {"HANDLERS": {"pm2.op": _echo}, "caps": lambda ctx: _pm2()}}, shared=True, pc="girni")
async def test_a_level_of_a_shared_pc(w):
    b = await w.browser(unlocked=True)
    assert (await b.req("pm2.op", id=1, name="x", op="stop"))["code"] == "need_signed"
    w.root.acts["pm2.op"] = {"allow": {"act": "pm2.op", "args": {"id": 1, "name": "x", "op": "stop"}}}
    assert (await b.signed("pm2.op", id=1, name="x", op="stop"))["data"]["args"]["op"] == "stop"


async def _pm2():
    return {"pm2": True}


@in_world(areas={"x": {"HANDLERS": ACTIONS}})
async def test_signed_actions_go_on_unchanged(w):
    b = await w.browser(unlocked=True)
    w.root.acts["net.wifi.scan"] = {"result": {"rows": []}}
    body = '{"act": "net.wifi.scan",  "args":{}, "sid":"x", "seq": 1}'
    assert (await b.ask("root", body=body, sig="abc"))["data"] == {"rows": []}
    call, = w.root.of("act")
    assert (call["body"], call["sig"], call["sid"]) == (body, "abc", b.ready["sid"])
    assert abs(call["opened_at"] - w.app.clock.now()) < 5
    w.root.acts["net.dns.set"] = {"change": {"id": "c1", "kind": "rev"}}
    assert (await b.signed("net.dns.set"))["data"] == {"change": {"id": "c1", "kind": "rev"}}
    w.root.acts["power.reboot"] = VpcError("wrong_pin", "Wrong PIN.", {"tries_left": 3})
    assert (await b.signed("power.reboot"))["extra"] == {"tries_left": 3}
    assert (await b.ask("root", body={"act": 1}, sig="x"))["code"] == "bad_args"
    # something that is not the agent's is not run, whatever comes back
    w.root.acts["auth.lock"] = {"allow": {"act": "auth.lock", "args": {}}}
    assert (await b.signed("auth.lock"))["code"] == "failed"


@in_world()
async def test_a_long_text_in_another_script_fits_to_vpc_root(w):
    b = await w.browser(unlocked=True)
    w.root.acts["net.wifi.scan"] = {"result": None}
    body = json.dumps({"act": "net.wifi.scan", "args": {"text": "é" * 900_000}}, ensure_ascii=False)
    await b.ws.send_str(json.dumps({"t": "root", "id": 1, "body": body, "sig": "s"}, ensure_ascii=False))
    assert (await b.until(lambda m: m["t"] == "res" and m["id"] == 1))["ok"]
    assert w.root.of("act")[0]["body"] == body


@in_world()
async def test_signed_actions_keep_their_order(w):
    b = await w.browser(unlocked=True)
    w.root.acts["net.wifi.scan"] = {"result": None}
    for n in range(20):
        await b.send(t="root", id=100 + n, body=json.dumps({"act": "net.wifi.scan", "seq": n}), sig="s")
    await eventually(lambda: len(w.root.of("act")) == 20)
    assert [json.loads(call["body"])["seq"] for call in w.root.of("act")] == list(range(20))


@in_world()
async def test_what_goes_to_vpc_root_under_its_own_name(w):
    b = await w.browser()
    w.root.answers["passkey_options"] = {"challenge": "c"}
    w.root.answers["login_pass"] = {"pass": "a.b"}
    w.root.answers["bio_enroll"] = {"reply": {"iv": "i", "ct": "c"}}
    assert (await b.ask("passkey_options"))["data"] == {"challenge": "c"}
    await b.ask("login_pass", host="pc-girni.docketrun.in", other="no")
    call, = w.root.of("login_pass")
    assert {k: v for k, v in call.items() if k != "id"} == {
        "op": "login_pass", "sid": b.ready["sid"], "host": "pc-girni.docketrun.in"}
    # a new passkey is added by a signed act only (6.2), so that nothing that runs as him can add one
    assert (await b.ask("passkey_register", cred_id="1"))["code"] == "bad_args"
    assert not w.root.of("passkey_register")
    assert (await b.ask("bio_enroll", seal={"a": 1}))["data"]["reply"]["ct"] == "c"
    w.root.answers["unlock"] = {"unlocked_until": None, "need": "pin"}
    assert (await b.ask("unlock", seal={}))["data"]["need"] == "pin"
    assert not b.session.unlocked
    assert (await b.ask("nonsense"))["code"] == "bad_args"
    for text in ('{"t":["x"],"id":1}', '{"t":"req","id":"1"}', '{"t":"req","id":true}', "[]", "[" * 90_000):
        await b.ws.send_str(text)                               # nobody is hurt, and it is still there
    assert (await b.ask("passkey_options"))["ok"]


@in_world(areas={"x": {"HANDLERS": ACTIONS}})
async def test_use_is_reported_and_not_too_often(w):
    b = await w.browser(unlocked=True)
    await b.req("power.screen_on")
    await b.req("power.screen_on")
    await b.send(t="active")
    await b.req("power.screen_on")
    assert len(w.root.of("active")) == 1
    w.later(6)
    await b.send(t="active")
    await eventually(lambda: len(w.root.of("active")) == 2)
    w.later(6)
    await b.ask("sub", topic="devices")             # a page that only stands there is no use
    assert len(w.root.of("active")) == 2


@in_world(areas={"x": {"HANDLERS": dict.fromkeys(("files.list", "net.ping", "files.upload", "term.paste"), _echo)}})
async def test_what_a_page_asks_by_itself_is_no_use(w):
    b = await w.browser(unlocked=True)

    async def reports(act, **args) -> int:
        w.later(20)
        before = len(w.root.of("active"))
        assert (await b.req(act, **args))["ok"]
        await b.ask("passkey_options")              # what was sent to vpc-root before it has arrived there
        return len(w.root.of("active")) - before
    look = {"path": "/", "hidden": True, "sort": "name", "desc": False, "page": 0}
    assert [await reports("files.list", **look) for _ in range(3)] == [0, 0, 0]         # the tree of the editor
    assert await reports("net.ping", host="x") == 0
    # the queue asks for each file when its turn comes, for hours if need be, though this one leaves an audit line
    assert await reports("files.upload", dir="/", name="a", size=1, mtime=1, overwrite=False) == 0
    assert await reports("term.paste", id="t1", text="ls") == 1                         # his hand, without a line


@in_world()
async def test_vpc_root_away(w):
    b = await w.browser(unlocked=True)
    await w.root.stop()
    assert await b.closed() == 1012
    with pytest.raises(aiohttp.WSServerHandshakeError):
        await w.socket()
    await w.root.start()
    await eventually(lambda: w.app.root.up, 8)
    await w.browser()


@in_world(areas={"x": {"TOPICS": {"live": Topic(1, _echo)}}})
async def test_the_end_of_a_browser_is_told(w):
    b = await w.browser()
    await b.ask("sub", topic="live")
    sid = b.ready["sid"]
    await b.close()
    await eventually(lambda: [call["sid"] for call in w.root.of("end")] == [sid])
    assert not w.app.sessions and not w.app.topics.feeds
