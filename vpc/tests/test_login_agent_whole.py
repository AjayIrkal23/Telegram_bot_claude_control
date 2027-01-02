"""The web login from one end to the other: a real vpc-root, the real agent, and a browser that signs and seals as the app
does (contracts 25.2). Only the door and the page are missing."""
from contextlib import asynccontextmanager

import aiohttp

from vpc.agent.app import App
from vpc.agent.areas import Areas, core
from vpc.agent.context import Topic
from vpc.tests.fixtures.rootlab import browser, lab, scenario, telegram  # noqa: F401
from vpc.tests.fixtures.rootlogin import PASSWORD, USER, browser_of, with_login


async def _figures(ctx, args):
    return {"pct": 7}


AREAS = {"core": core, "x": type("Figures", (), {"TOPICS": {"live": Topic(0.1, _figures)}, "HANDLERS": {}})}


@asynccontextmanager
async def agent_beside(it):
    """The agent of the PC of `it`, on a socket of its own, with a connection from a browser."""
    state, origin = it.folder / "agent", f"https://{it.host}"
    state.mkdir()
    app = App({"pc": it.pc, "host": it.host, "shared": False, "origins": [origin], "state_dir": str(state),
               "root_socket": it.settings["root_socket"], "web_root": str(state), "path": str(state / "agent.json")},
              Areas(AREAS))
    app.clock.poll, app.door.start = 0.02, lambda: None
    await app.start()
    http = aiohttp.ClientSession(connector=aiohttp.UnixConnector(str(state / "agent.sock")))
    try:
        async with http.ws_connect("http://agent/ws/rpc", headers={"Origin": origin,
                                                                   "X-Vpc-Addr": "192.0.2.10:5000"}) as ws:
            yield app, ws
    finally:
        await http.close()
        await app.stop()


async def said(ws, kind: str) -> dict:
    """The next message of that kind."""
    while True:
        message = await ws.receive_json(timeout=10)
        if message["t"] == kind:
            return message


async def asked(ws, number: int, **message) -> dict:
    await ws.send_json({"id": number} | message)
    while True:
        answer = await ws.receive_json(timeout=10)
        if answer["t"] == "res" and answer["id"] == number:
            return answer


@scenario
async def test_a_browser_signs_in_watches_and_may_do_nothing_more_until_the_login_ends(lab):
    async with lab() as it:
        it.core.emit = it.server.emit           # what vpc-root says reaches the agent
        await with_login(it)
        web = browser_of(it)
        async with agent_beside(it) as (app, ws):
            hello = await said(ws, "hello")
            assert hello["login"] is True and hello["root_pub"]
            name, host, nonce = web.name, it.host, hello["nonce"]
            seal = it.browser("login_seal", name=name, root_pub=hello["root_pub"], host=host, nonce=nonce, user=USER,
                              password=PASSWORD)
            await ws.send_json({"t": "login", "pub": it.browser("pub", name=name), "browser": "chrome", "os": "linux",
                                "sig": it.browser("login_try", name=name, host=host, nonce=nonce), "own": True,
                                "seal": seal})
            device = (await said(ws, "signed_in"))["device"]
            await ws.send_json({"t": "auth", "device": device, "platform": "browser",
                                "sig": it.browser("auth", name=name, host=host, nonce=nonce)})
            ready = await said(ws, "ready")
            assert ready["unlocked_until"] is None and ready["look_until"] > it.core.clock.wall()
            assert ready["device"]["control"] is False and ready["first"] == "phone" and "temp" not in ready
            assert (await asked(ws, 1, t="sub", topic="live"))["ok"]
            assert (await said(ws, "ev"))["data"] == {"pct": 7}
            assert (await asked(ws, 2, t="req", act="net.ping", args={"host": "x"}))["code"] == "need_phone"
            it.pass_time(31 * 86400)            # 30 days without use
            assert (await said(ws, "locked"))["reason"] == "login"
            assert not ws.closed
            assert (await asked(ws, 3, t="sub", topic="live"))["code"] == "locked"
