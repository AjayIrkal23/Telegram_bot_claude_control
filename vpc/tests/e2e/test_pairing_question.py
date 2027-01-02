"""A PC of the stand asks a pairing question (`agent/devices/pairing.py`): the real agent, a stand-in of BlueZ on a bus
of its own in the place of the system's, and the answer of the phone that began the pairing."""
import asyncio
import shutil

import pytest
from client import Device
from dbus_fast import MessageType
from stack import PIN, Stack

from vpc.tests.data.net_dev.dbusfake import BlueZ, private_bus

HEADSET = "BB:00:00:00:00:02"                   # the one of the stand-in that is not paired yet
pytestmark = pytest.mark.skipif(not shutil.which("go"), reason="the front and the door are built with Go")


async def pair_the_headset(stack: Stack, address: str) -> None:
    async with BlueZ(address) as bluez, Device(stack) as phone:
        await phone.connect()
        await phone.pair((await asyncio.to_thread(phone.pc.admin, "pair"))["code"])
        await phone.auth()
        await phone.ask("unlock", seal=phone.seal(pin=PIN))
        # Its answer comes only when the question is answered, so it is not waited for here.
        await phone.ws.send_json({"t": "req", "id": 100, "rid": "pairing-1", "act": "bt.pair",
                                  "args": {"address": HEADSET}})
        asked = (await phone.wait("ask"))["ask"]
        assert (asked["kind"], asked["name"], asked["device"], asked["value"]) == (
            "confirm", "Headset", HEADSET, "004711")
        said = await phone.ask("req", act="bt.answer", args={"ask": asked["id"], "ok": True})
        assert said["ok"], said
        paired = await phone.wait("res", 100)
        assert paired["ok"], paired
        assert bluez.asked == [MessageType.METHOD_RETURN]           # BlueZ heard the yes
        assert bluez.objects[bluez.headset]["org.bluez.Device1"]["Trusted"].value is True


def test_the_phone_that_began_a_pairing_is_asked_and_its_answer_reaches_bluez():
    with private_bus() as address:
        stack = Stack(names=("mercy",))
        stack.pcs["mercy"].system_bus = address
        with stack:
            (stack.pcs["mercy"].dir / "fixtures/caps.json").write_text('{"bluetooth": true}')   # this PC has no radio
            asyncio.run(asyncio.wait_for(pair_the_headset(stack, address), 60))
