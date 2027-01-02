"""The rows of the paired devices, the door for browsers and the app as a whole (contracts 5, 10.3, 16)."""
import hashlib
import json
import os

from vpc.common.protocol import b64u, lp, unb64u
from vpc.tests.machines.case import Case, keep, says, sh, until
from vpc.tests.machines.cases.overview import act, refused, secret_act, told, topic
from vpc.tests.machines.cases.users import logged, mine, second, stored
from vpc.tests.machines.device import Device
from vpc.tests.machines.machine import USER


async def _devices(world) -> dict:
    return (await stored(world, "devices"))["devices"]


async def _remove_it(world) -> None:
    for device in set(await _devices(world)) - {mine(world)}:
        await act(world, "vpc.devices.remove", {"device": device})


async def _rename(world):
    device = await second(world)
    await act(world, "vpc.devices.rename", {"device": device, "label": "Second one"})
    return device


async def _rename_proof(world, device):
    found = (await _devices(world))[device]
    keep(world, "device.json", {k: found[k] for k in ("id", "label")})
    assert found["label"] == "Second one"


async def _remove(world):
    device = await second(world)
    await act(world, "vpc.devices.remove", {"device": device})
    return device


async def _remove_proof(world, device):
    assert device not in await _devices(world)
    keep(world, "proof.json", {"gone": device, "log": await logged(world, "vpc.devices.remove")})


async def _remove_browsers(world):
    await second(world)
    before = len(await _devices(world))
    try:
        await act(world, "vpc.devices.remove_browsers")
    except ConnectionError as ended:        # this phone is a browser too: it is signed out with the others
        assert ended.args == (4001,), ended
    return before


async def _remove_browsers_proof(world, before):
    async def no_browser():
        return not [e for e in (await _devices(world)).values() if e["door"] == "web"]
    await until("every browser is out", no_browser, 30, 1)
    keep(world, "proof.json", {"devices before": before, "of the web door after": 0})


async def _pair_code(world):
    reply = await secret_act(world, "vpc.pair.code", {})
    device = await second(world, reply["code"])
    return device


async def _pair_proof(world, device):
    found = (await _devices(world))[device]
    keep(world, "device.json", {k: found[k] for k in ("id", "control", "door")})
    assert found["control"]


class _Asking:
    """A browser that asks to be let in: it shows a number, and waits (contracts 5.3)."""

    def __init__(self, world):
        self.browser = Device(world.s, world.s.who["host"])
        self.host = world.s.who["host"]

    async def __aenter__(self):
        return self

    async def number(self) -> str:
        await self.browser.__aenter__()
        await self.browser.connect()
        pub, half = self.browser.pub, os.urandom(32)
        commit = hashlib.sha256(lp("vpc1 web commit", self.host, pub, half)).digest()
        await self.browser.ws.send_json({"t": "web_begin", "pub": b64u(pub), "commit": b64u(commit)})
        challenge = await self.browser.wait("web_challenge")
        await self.browser.ws.send_json({"t": "web_reveal", "req": challenge["req"], "n_b": b64u(half),
                                         "browser": "chrome", "os": "linux", "own": True})
        await self.browser.wait("web_wait")
        both = lp("vpc1 web pair", self.host, pub, half, unb64u(challenge["root_pub"]), unb64u(challenge["nonce_p"]))
        digest = hashlib.sha256(lp("vpc1 web number", both)).digest()
        return f"{int.from_bytes(digest[:8], 'big') % 10**8:08d}"

    async def __aexit__(self, *_):
        await self.browser.__aexit__(None, None, None)


async def _approve(world):
    async with _Asking(world) as asking:
        number = await asking.number()
        await act(world, "vpc.web.approve", {"number": number})
        return hashlib.sha256(asking.browser.pub).hexdigest()[:16]


async def _approve_proof(world, device):
    found = (await _devices(world))[device]
    keep(world, "device.json", {k: found[k] for k in ("id", "label", "control", "door")})
    assert found["control"] and found["door"] == "web"


async def _door(world):
    opened = await act(world, "vpc.web.door", {"open": True})
    assert opened["asking"] and opened["code"]
    try:
        await act(world, "vpc.web.door", {"open": False})
    except ConnectionError as ended:        # shut for every browser, this phone among them: before or after the answer
        assert ended.args == (4001,), ended


async def _door_proof(world, _):
    said = await told(world.m, "vpc status", "door for browsers: closed")
    assert not (await stored(world, "state"))["door"]
    keep(world, "status.txt", said)


async def _lock_all(world):
    await act(world, "vpc.lock_all")
    return await refused(world, "vpc.devices.rename", {"device": mine(world), "label": "x"}, "locked")


async def _lock_all_proof(world, said):
    keep(world, "proof.json", {"then": said, "log": await told(
        world.m, "grep -h '\"ev\":\"lock_all\"' /var/log/vpc/audit-*.log | tail -1", "lock_all")})


async def _unlock(world):
    await world.d.unlock(world.s.who["pin"])


async def _off(world):
    await act(world, "vpc.off")


async def _off_proof(world, _):
    keep(world, "status.txt", await told(world.m, "vpc status", r"off \(sudo vpc on\)"))


async def _audit(world):
    await act(world, "vpc.devices.rename", {"device": mine(world), "label": "Ajay's phone"})
    return await act(world, "vpc.audit", {"limit": 5})


async def _audit_proof(world, found):
    last = json.loads(await sh(world.m, "cat /var/log/vpc/audit-*.log | tail -1"))
    keep(world, "proof.json", {"the app": found["rows"][0], "the log": {k: last[k] for k in ("seq", "ev", "device")}})
    assert found["rows"][0]["seq"] == last["seq"] and found["rows"][0]["detail"] == last["detail"]
    says(json.dumps(found["rows"][0]["detail"]), "vpc.devices.rename")


_PREFS = "cat /home/tester/.local/state/vpc/prefs.json 2>/dev/null || echo none"


async def _prefs(world):
    await act(world, "vpc.prefs.set", {"key": "pins", "value": json.dumps(["vpc-test-pin"])})


async def _prefs_proof(world, _):
    keep(world, "prefs.json", await told(world.m, _PREFS, "vpc-test-pin", USER))


async def _prefs_back(world):
    await act(world, "vpc.prefs.set", {"key": "pins", "value": "null"})


async def _topic(world):
    return await topic(world, "devices")


async def _topic_proof(world, found):
    listed, state = await _devices(world), await stored(world, "state")
    keep(world, "proof.json", {"the app": found, "on disk": sorted(listed)})
    assert {row["id"] for row in found["rows"]} == set(listed) and found["browser_door"] is state["door"]
    assert [row["id"] for row in found["rows"] if row["this"]] == [mine(world)]


CASES = {
    "vpc.devices.rename": Case(_rename, _rename_proof, _remove_it),
    "vpc.devices.remove": Case(_remove, _remove_proof),
    "vpc.devices.remove_browsers": Case(_remove_browsers, _remove_browsers_proof, breaks=True),
    "vpc.pair.code": Case(_pair_code, _pair_proof, _remove_it),
    "vpc.web.approve": Case(_approve, _approve_proof, _remove_it),
    "vpc.web.door": Case(_door, _door_proof, breaks=True),
    "vpc.lock_all": Case(_lock_all, _lock_all_proof, _unlock),
    "vpc.off": Case(_off, _off_proof, breaks=True),
    "vpc.audit": Case(_audit, _audit_proof),
    "vpc.prefs.set": Case(_prefs, _prefs_proof, _prefs_back),
    "topic.devices": Case(_topic, _topic_proof),
}
