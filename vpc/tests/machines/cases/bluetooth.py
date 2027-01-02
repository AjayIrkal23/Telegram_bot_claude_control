"""The rows of Bluetooth (contracts 10.3): the machine has two controllers, the PC's and another that plays the device
of somebody. bluetoothctl is the proof. Both belong to one daemon, whose default agent is the one that asked last: the
other one's asks nobody (NoInputNoOutput), and ours takes the default over when the PC lets itself be seen."""
import asyncio
import json

from vpc.tests.machines.case import Case, keep, says, sh, until
from vpc.tests.machines.cases.overview import act, told, topic
from vpc.tests.machines.device import Refused

_LIST = "bluetoothctl list"
_SHOW = "bluetoothctl show"
_OTHER_LOG = "/tmp/other.log"


async def _addresses(world) -> tuple[str, str]:
    """(the PC's controller, the other one)."""
    lines = (await sh(world.m, _LIST)).splitlines()
    mine = next(line.split()[1] for line in lines if "[default]" in line)
    return mine, next(line.split()[1] for line in lines if "[default]" not in line)


async def _other(world, then: str = "", seconds: int = 240) -> str:
    """The other controller as a device that can be found, run by its own bluetoothctl; `then`: more of its words."""
    mine, other = await _addresses(world)
    words = [f"select {other}", "power on", "discoverable on", "pairable on", "agent off", "agent NoInputNoOutput",
             "default-agent"]
    # its `yes` answers "Authorize service?", which it asks when the PC connects
    script = "; ".join([f"echo '{word}'; sleep 1" for word in words]
                       + ([then.format(mine=mine)] if then else [])
                       + [f"timeout {seconds} sh -c 'while sleep 2; do echo yes; done'"])
    await sh(world.m, f"setsid -f sh -c \"({script}) | bluetoothctl >{_OTHER_LOG} 2>&1\" >/dev/null 2>&1")
    return other


async def _back(world) -> None:
    mine, other = await _addresses(world)
    await sh(world.m, f"pkill -x bluetoothctl; bluetoothctl select {mine} >/dev/null; bluetoothctl scan off >/dev/null "
                      f"2>&1; bluetoothctl remove {other} >/dev/null 2>&1; bluetoothctl power on >/dev/null; "
                      # the other side forgets too, else its next `pair` says "already exists" and asks nothing
                      f"(echo 'select {other}'; sleep 1; echo 'remove {mine}'; sleep 2) | bluetoothctl >/dev/null; true")


async def _found(world, **more) -> str:
    """The other controller as the page finds it after a search."""
    other = await _other(world, **more)
    await act(world, "bt.scan", {"on": True})

    async def look():
        return any(d["address"] == other for d in (await topic(world, "bt"))["devices"])
    await until("the other controller in the list", look, 60, 3)
    return other


def on_other(action: str, args: dict, ask: str, becomes: str) -> Case:
    async def do(world):
        other = await _found(world)
        await act(world, action, {"address": other} | args)
        return other

    async def proof(world, other):
        keep(world, "info.txt", await told(world.m, ask.format(address=other), becomes))
    return Case(do, proof, _back)


async def _power(world):
    await act(world, "bt.power", {"on": False})


async def _power_proof(world, _):
    keep(world, "show.txt", await told(world.m, _SHOW, "Powered: no"))


async def _visible(world):
    await act(world, "bt.discoverable", {"on": True})


async def _visible_proof(world, _):
    keep(world, "show.txt", await told(world.m, _SHOW, "Discoverable: yes"))
    await act(world, "bt.discoverable", {"on": False})
    await told(world.m, _SHOW, "Discoverable: no")


async def _scan(world):
    return await _found(world)


async def _scan_proof(world, other):
    said = await told(world.m, _SHOW, "Discovering: yes")
    keep(world, "proof.json", {"show": said, "devices": await sh(world.m, "bluetoothctl devices")})


async def _pair(world):
    """As the page does it: what the PC asks while it pairs gets a yes, until the request is answered. Here one daemon
    holds both ends of the sound profile and the connect behind the pairing collides: the app says that it is paired and
    did not connect, which is so."""
    await _back(world)                  # nothing of an earlier row's pairing is left on either side
    other = await _found(world)
    d = world.d
    d.number += 1
    number = d.number
    await d.ws.send_json({"t": "req", "id": number, "act": "bt.pair", "args": {"address": other},
                          "rid": f"pair{number:08d}"})
    while True:
        for message in [m for m in d.seen if m["t"] == "ask"]:
            d.seen.remove(message)
            if message["ask"]["kind"] in ("confirm", "authorize"):
                try:
                    await act(world, "bt.answer", {"ask": message["ask"]["id"], "ok": True})
                except Refused as error:        # it ended by itself meanwhile, as the sheet of the page would
                    if error.code != "not_found":
                        raise
        found = next((m for m in d.seen if m["t"] == "res" and m.get("id") == number), None)
        if found:
            d.seen.remove(found)
            if not str(found.get("msg")).startswith("It is paired now, but it did not connect"):
                d._data(found)
            return other
        d.seen.append(json.loads((await d.ws.receive(timeout=100)).data))


async def _pair_proof(world, other):
    keep(world, "info.txt", await told(world.m, f"bluetoothctl info {other}", r"Paired: yes[\s\S]*Trusted: yes"))


async def _paired(world) -> str:
    other = await _pair(world)
    await told(world.m, f"bluetoothctl info {other}", "Paired: yes")
    return other


async def _connect(world):
    other = await _paired(world)
    await asyncio.sleep(10)             # what still tries to connect gives up
    await act(world, "bt.disconnect", {"address": other})
    await asyncio.sleep(8)
    await act(world, "bt.connect", {"address": other})
    return other


async def _connect_proof(world, other):
    keep(world, "info.txt", await told(world.m, f"bluetoothctl info {other}", "Connected: yes"))


async def _disconnect(world):
    other = await _paired(world)
    await act(world, "bt.disconnect", {"address": other})
    return other


async def _disconnect_proof(world, other):
    keep(world, "info.txt", await told(world.m, f"bluetoothctl info {other}", "Connected: no"))


async def _answer(world):
    """The other device asks to pair while the PC can be seen; the question comes to the page, which says yes."""
    await _back(world)
    other = await _other(world, then="echo 'scan on'; sleep 25; echo 'pair {mine}'")
    await asyncio.sleep(10)             # the other one has asked for the default: ours asks after it, and wins
    await act(world, "bt.discoverable", {"on": True})
    asked = (await world.d.wait("ask", seconds=60))["ask"]
    await act(world, "bt.answer", {"ask": asked["id"], "ok": True})
    return other, asked


async def _answer_proof(world, got):
    other, asked = got
    said = await told(world.m, f"bluetoothctl info {other}", "Paired: yes")
    keep(world, "proof.json", {"the question": asked, "info": said})


async def _topic(world):
    return await topic(world, "bt")


async def _topic_proof(world, found):
    said = await sh(world.m, _SHOW)
    keep(world, "proof.json", {"the app": found, "show": said})
    says(said, f"Powered: {'yes' if found['powered'] else 'no'}")
    assert found["present"] and found["powered"]


CASES = {
    "bt.power": Case(_power, _power_proof, _back), "bt.discoverable": Case(_visible, _visible_proof),
    "bt.scan": Case(_scan, _scan_proof, _back),
    "bt.trust": on_other("bt.trust", {"on": True}, "bluetoothctl info {address}", "Trusted: yes"),
    "bt.block": on_other("bt.block", {"on": True}, "bluetoothctl info {address}", "Blocked: yes"),
    "bt.forget": on_other("bt.forget", {}, "bluetoothctl devices | grep -c {address} || true", "^0"),
    "bt.pair": Case(_pair, _pair_proof, _back), "bt.connect": Case(_connect, _connect_proof, _back),
    "bt.disconnect": Case(_disconnect, _disconnect_proof, _back),
    "bt.answer": Case(_answer, _answer_proof, _back), "topic.bt": Case(_topic, _topic_proof),
}
