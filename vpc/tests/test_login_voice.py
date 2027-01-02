"""The voice door against the three ways a ticket could open the microphone: asked for by a browser that may only look,
used a second time, used after a lock. A real vpc-root and the real agent; only the program of the microphone is not
started, its start is written down."""
import asyncio
from contextlib import asynccontextmanager

import aiohttp

from vpc.agent.areas import Areas, core, talk
from vpc.agent.app import App
from vpc.agent.context import Ctx
from vpc.common.protocol import b64u
from vpc.tests.fixtures.rootlab import PIN, browser, lab, scenario, telegram  # noqa: F401
from vpc.tests.fixtures.rootlogin import PASSWORD, USER, browser_of, with_login

DEVICES = {"ready": True, "why": None, "mic": {"ref": "m"}, "speaker": {"ref": "s"}}


def no_microphone(monkeypatch) -> list:
    """-> what was started as the program of a conversation."""
    started = []

    async def parts():
        return True

    async def devices(ctx, args):
        return dict(DEVICES)

    async def put_back(app):
        return None

    async def start(argv, env, **pipes):
        started.append(argv)
        raise OSError("no microphone in a test")

    async def env(ctx):
        return {}

    monkeypatch.setattr(talk, "_ask_parts", parts)
    monkeypatch.setattr(talk.devices, "read", devices)
    monkeypatch.setattr(talk.devices, "put_back", put_back)
    monkeypatch.setattr(talk.programs, "start", start)
    monkeypatch.setattr(Ctx, "env", env)
    return started


@asynccontextmanager
async def agent_with_voice(it):
    state, fixtures = it.folder / "agent", it.folder / "agent_fixtures"
    state.mkdir()
    fixtures.mkdir()
    (fixtures / "caps.json").write_text('{"talk": true}')
    app = App({"pc": it.pc, "host": it.host, "shared": False, "origins": [f"https://{it.host}"], "state_dir": str(state),
               "root_socket": it.settings["root_socket"], "web_root": str(state), "path": str(state / "agent.json"),
               "fixtures": str(fixtures)}, Areas({"core": core, "talk": talk}))
    app.clock.poll, app.door.start = 0.02, lambda: None
    await app.start()
    http = aiohttp.ClientSession(connector=aiohttp.UnixConnector(str(state / "agent.sock")))
    try:
        yield http
    finally:
        await http.close()
        await app.stop()


def socket(it, http, path: str):
    return http.ws_connect(f"http://agent/ws/{path}", headers={"Origin": f"https://{it.host}",
                                                              "X-Vpc-Addr": "192.0.2.10:5000"})


async def said(ws, kind: str) -> dict:
    while True:
        message = await ws.receive_json(timeout=10)
        if message["t"] == kind:
            return message


async def open_talk(ws, number: int) -> dict:
    await ws.send_json({"t": "req", "id": number, "act": "talk.open", "args": {"rtc": False}})
    while True:
        answer = await said(ws, "res")
        if answer["id"] == number:
            return answer


async def use(it, http, ticket: str) -> int:
    """Hands the ticket to the voice door -> the code with which the socket ends."""
    async with socket(it, http, "talk") as ws:
        await ws.send_json({"ticket": ticket})
        while (got := await ws.receive(timeout=10)).type == aiohttp.WSMsgType.TEXT:
            pass
        return ws.close_code


@scenario
async def test_no_ticket_opens_the_microphone_for_a_looking_browser_twice_or_after_a_lock(lab, monkeypatch):
    started = no_microphone(monkeypatch)
    async with lab() as it:
        it.core.emit = it.server.emit
        phone = await with_login(it)
        web = browser_of(it)
        async with agent_with_voice(it) as http:
            async with socket(it, http, "rpc") as looks:
                hello = await said(looks, "hello")
                host, name, nonce = it.host, web.name, hello["nonce"]
                seal = it.browser("login_seal", name=name, root_pub=hello["root_pub"], host=host, nonce=nonce,
                                  user=USER, password=PASSWORD)
                await looks.send_json({"t": "login", "pub": it.browser("pub", name=name), "browser": "chrome",
                                       "os": "linux", "own": True, "seal": seal,
                                       "sig": it.browser("login_try", name=name, host=host, nonce=nonce)})
                device = (await said(looks, "signed_in"))["device"]
                await looks.send_json({"t": "auth", "device": device, "platform": "browser",
                                       "sig": it.browser("auth", name=name, host=host, nonce=nonce)})
                await said(looks, "ready")
                assert (await open_talk(looks, 1))["code"] == "need_phone"
                assert await use(it, http, "a-ticket-of-nobody") == 4001 and not started

            async with socket(it, http, "rpc") as his:
                nonce = (await said(his, "hello"))["nonce"]
                await his.send_json({"t": "auth", "device": phone.device, "platform": "android",
                                     "sig": it.browser("auth", name=phone.name, host=it.host, nonce=nonce),
                                     "init_data": it.telegram.init_data(it.core.clock.wall())})
                ready = await said(his, "ready")
                phone.sid = ready["sid"]
                await his.send_json({"t": "unlock", "id": 2, "seal": phone.seal(pin=PIN)})
                assert (await said(his, "res"))["ok"] and ready["root_pub"] == b64u(it.core.key.public)

                ticket = (await open_talk(his, 3))["data"]["ticket"]
                assert await use(it, http, ticket) == 1000 and len(started) == 1        # the good one, once
                assert await use(it, http, ticket) == 4001 and len(started) == 1

                ticket = (await open_talk(his, 4))["data"]["ticket"]
                await it.admin("lock_all")
                await said(his, "locked")
                assert await use(it, http, ticket) == 4001 and len(started) == 1
                assert (await open_talk(his, 5))["code"] == "locked"
                await asyncio.sleep(0.1)
                assert len(started) == 1
