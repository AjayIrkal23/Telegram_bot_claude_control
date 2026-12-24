"""The five messages that a stranger can send to vpc-root, with broken input; and what a program of the user may do anyway."""
import asyncio
import json
import random

from vpc.common.protocol import VpcError, b64u
from vpc.root import ops
from vpc.tests.fixtures.rootlab import browser, lab, scenario, telegram  # noqa: F401

RND = random.Random(7)
POOL = [None, True, 0, -1, 1e308, 2**70, "", "a", "\x00", "\ud800", "A" * 43, "A" * 87, "A" * 9000, [], {}, {"a": 1}, "../x", "é" * 60,
        b64u(bytes(32)), b64u(b"\x04" + bytes(64)), b64u(bytes(64)), "https://pc.docketrun.in", "android", "browser", "chrome", "windows",
        "user=%7B%22id%22%3A1%7D&auth_date=1&signature=AA&hash=0", "a=1&a=2", "signature=" + "A" * 86 + "&auth_date=٣&user=[]"]


@scenario
async def test_broken_input_is_only_refused(lab):
    async with lab() as it:
        broke, counted = [], {}
        it.core.broke = lambda error: broke.append(repr(error))
        phone = await it.ready()
        before = len(it.telegram.calls)
        for _ in range(6000):
            op = RND.choice(("auth", "pair", "web_begin", "web_reveal", "web_resume"))
            nonce = (await it.op("nonce"))["nonce"]
            given = {name: RND.choice(POOL) for name in ops.OPS[op][1]}
            if RND.random() < 0.8:
                given |= {"nonce": nonce, "origin": phone.origin, "addr": "203.0.113.9:1"}
            if RND.random() < 0.5 and "device" in given:
                given["device"] = phone.device
            request = json.loads(json.dumps({"op": op, **given}))
            try:
                work, clean = ops.find(request, False)
                data = work(it.core, **clean)
                counted["ok " + op] = counted.get("ok " + op, 0) + 1
                del data
            except VpcError as error:
                counted[error.code] = counted.get(error.code, 0) + 1
        await asyncio.sleep(0.2)
        print(counted, "broke:", broke[:3], "messages in the chat:", len(it.telegram.calls) - before)
        assert not broke and phone.device in it.core.devices.all


@scenario
async def test_a_program_of_the_user_needs_no_wrong_pins(lab):
    async with lab() as it:
        phone = await it.ready()
        await it.admin("remove", root=False, device=phone.device)
        assert phone.device not in it.core.devices.all
        print("removed over the socket of the agent, without one PIN")
