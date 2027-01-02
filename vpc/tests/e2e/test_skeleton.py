"""The walking skeleton (SPEC, "Order"): a device goes through the front and the door to the agent and vpc-root, pairs
with a code, unlocks with the PIN and runs a request. All parts are the real ones."""
import asyncio
import json
import shutil
import struct
import subprocess
import sys
import time
from pathlib import Path

import aiohttp
import pytest
from client import GIRNI, MERCY, Device
from stack import PIN, Stack

from vpc.common.protocol import b64u

pytestmark = pytest.mark.skipif(not shutil.which("go"), reason="the front and the door are built with Go")


@pytest.fixture(scope="module")
def stack():
    with Stack() as running:
        yield running


def run(test):
    asyncio.run(asyncio.wait_for(test, 90))


@pytest.mark.parametrize("name", ["mercy", "girni"])
def test_pair_unlock_and_one_request(stack, name):
    async def test():
        pc = stack.pcs[name]
        async with Device(stack, name) as phone:
            async with phone.http.get(phone.url("/healthz")) as answer:
                assert answer.status == 200 and (await answer.text()).strip() == "ok"
            await phone.connect()
            assert phone.hello["pc"] == name and phone.hello["host"] == pc.host
            code = await asyncio.to_thread(pc.admin, "pair")
            await phone.pair(code["code"])
            ready = await phone.auth()
            assert ready["device"]["label"] == "Ajay's phone" and ready["device"]["door"] == "tg"
            assert ready["device"]["phone"] is True and ready["pin_set"] is True and ready["unlocked_until"] is None
            assert ready["root_pub"] == b64u(phone.root_pub) and ready["pc"]["shared"] is pc.shared
            assert ready["switches"]["screen_view_first"] is pc.shared

            wanted = {"key": "pins", "value": '["wifi"]'}
            assert (await phone.ask("req", act="vpc.prefs.set", args=wanted))["code"] == "locked"
            wrong = await phone.ask("unlock", seal=phone.seal(pin="135790"))
            assert wrong["code"] == "wrong_pin" and wrong["extra"]["tries_left"] == 4
            unlocked = await phone.ask("unlock", seal=phone.seal(pin=PIN))
            assert unlocked["ok"] and unlocked["data"]["unlocked_until"] > time.time()
            assert (await phone.ask("req", act="vpc.prefs.set", args=wanted))["ok"]

            assert (await phone.ask("sub", topic="devices", args={}))["ok"]
            row, = (await phone.wait("ev"))["data"]["rows"]
            assert row["this"] is True and row["origin"] == MERCY
            rows = (await phone.signed("vpc.audit", {"limit": 50}))["data"]["rows"]
            assert {"pair", "auth", "unlock", "unlock_fail"} <= {line["ev"] for line in rows}
            viewer, = (await asyncio.to_thread(pc.chat, "status"))["viewers"]
            assert viewer["label"] == "Ajay's phone"
        mine = [m for m in stack.telegram.messages() if name in json.dumps(m)]
        assert any("New device" in message.get("text", "") for message in mine)
    run(test())


def test_an_action_of_the_agent_that_wants_the_pin(stack):
    """`D`, by the agent: vpc-root allows it, the agent runs it, and nothing runs without the PIN."""
    fixtures = stack.pcs["mercy"].dir / "fixtures"
    (fixtures / "acts").mkdir(exist_ok=True)
    (fixtures / "acts" / "power.unlock.json").write_text('{"changed": true}')
    (fixtures / "acts" / "power.lock.json").write_text("null")
    done = stack.pcs["mercy"].dir / "agent" / "acts.log"

    async def test():
        async with Device(stack) as phone:
            await phone.connect()
            await phone.pair((await asyncio.to_thread(phone.pc.admin, "pair"))["code"])
            await phone.auth()
            await phone.ask("unlock", seal=phone.seal(pin=PIN))
            assert (await phone.ask("req", act="power.unlock", args={}))["code"] == "need_signed"
            assert (await phone.signed("power.unlock"))["code"] == "need_pin"
            assert not done.exists()
            answer = await phone.signed("power.unlock", seal=phone.seal(pin=PIN))
            assert answer["data"] == {"changed": True}, answer
            await asyncio.to_thread(phone.pc.chat, "lock_all")
            assert (await phone.wait("locked"))["reason"] == "lock_all"
            await asyncio.to_thread(stack.wait, lambda: len(done.read_text().splitlines()) == 2, "the lock")
            assert [json.loads(line)["act"] for line in done.read_text().splitlines()] == ["power.unlock", "power.lock"]
            assert (await phone.ask("req", act="job.cancel", args={"id": "j"}))["code"] == "locked"
    try:
        run(test())
    finally:
        shutil.rmtree(fixtures / "acts")


def test_who_does_not_belong_here(stack):
    async def test():
        async with Device(stack, origin=GIRNI) as wrong_page, Device(stack) as stranger, Device(stack, tg=False) as web:
            with pytest.raises(aiohttp.WSServerHandshakeError) as error:
                await wrong_page.connect()                      # mercy takes no page that girni delivers
            assert error.value.status == 403
            await stranger.connect()
            with pytest.raises(asyncio.TimeoutError):
                await asyncio.gather(stranger.wait("nothing", seconds=0.2))
            await stranger.ws.send_json({"t": "auth", "device": "0" * 16, "sig": "x", "platform": "browser"})
            assert (await stranger.wait("refused"))["code"] == "unknown_device"
            await web.connect()
            await web.pair((await asyncio.to_thread(web.pc.admin, "pair"))["code"])
            await web.auth()
            assert web.ready["device"]["door"] == "web"
            assert (await web.ask("sub", topic="live", args={}))["code"] in ("locked", "not_supported")
            await web.ws.send_str("x" * 5_000_000)
            with pytest.raises((ConnectionError, aiohttp.ClientError)):
                await web.wait("nothing")
    run(test())


def test_off_and_on(stack):
    async def test():
        async with Device(stack, "girni", origin=GIRNI) as phone:
            await phone.connect()
            await phone.pair((await asyncio.to_thread(phone.pc.admin, "pair"))["code"])
            await phone.auth()
            await asyncio.to_thread(phone.pc.chat, "off")
            while (await phone.wait("locked"))["reason"] != "off":      # first everything is locked, then it is off
                pass
            with pytest.raises(ConnectionError, match="4001"):          # and hears why, before the door cuts everybody
                await phone.wait("nothing")
            assert not (await asyncio.to_thread(phone.pc.chat, "page"))["up"]
            await asyncio.to_thread(stack.wait, lambda: phone.pc.chat("status")["links"] == 0, "the end of the door")
            with pytest.raises((aiohttp.ClientError, asyncio.TimeoutError)):
                async with phone.http.get(phone.url("/"), timeout=aiohttp.ClientTimeout(2)) as answer:
                    await answer.text()
            await asyncio.to_thread(phone.pc.admin, "on")
            await asyncio.to_thread(stack.wait, lambda: phone.pc.chat("page")["up"], "on")
            await phone.connect()
            assert (await phone.auth())["pc"]["name"] == "girni"
    run(test())


def test_vpc_root_is_started_again(stack):
    """Every browser logs in anew, and the agent finds its way back by itself."""
    async def test():
        async with Device(stack) as phone:
            await phone.connect()
            await phone.pair((await asyncio.to_thread(phone.pc.admin, "pair"))["code"])
            await phone.auth()
            await phone.ask("unlock", seal=phone.seal(pin=PIN))
            await asyncio.to_thread(stack.end, "mercy-root")
            with pytest.raises(ConnectionError):
                await phone.wait("nothing")
            await asyncio.to_thread(phone.pc.start_root)
            for _ in range(100):
                try:
                    await phone.connect()
                    break
                except aiohttp.WSServerHandshakeError:
                    await asyncio.sleep(0.1)
            assert (await phone.auth())["unlocked_until"] is None
    run(test())


def test_the_fake_screen(tmp_path):
    """It speaks as the real child does (contracts 14.4): header and picture, and `pause` and `resume` to the agent."""
    log = tmp_path / "screen.jsonl"
    child = subprocess.Popen([sys.executable, str(Path(__file__).with_name("fake_screen.py"))], stdin=subprocess.PIPE,
                             stdout=subprocess.PIPE, env={"VPC_FAKE_SCREEN": str(log)})

    def frame() -> tuple[int, bytes]:
        length, kind = struct.unpack(">IB", child.stdout.read(5))
        return kind, child.stdout.read(length)

    def say(**message) -> None:
        child.stdin.write(json.dumps(message).encode() + b"\n")
        child.stdin.flush()
    say(monitor="DP-4", codecs=["vp8", "jpeg"])
    assert json.loads(frame()[1])["codec"] == "vp8"
    kind, data = frame()
    assert kind == 1 and struct.unpack("<BBHI", data[:8]) == (1, 1, 0, 1) and len(data) > 12
    for word in ("pause", "resume"):
        say(t=word)
        while (got := frame())[0] != 3:
            pass
        assert json.loads(got[1]) == {"t": word}
    assert frame()[0] == 1
    child.stdin.close()
    child.stdout.read()
    assert child.wait(5) == 0
    assert [json.loads(line)["t"] for line in log.read_text().splitlines()] == ["config", "pause", "resume", "end"]
