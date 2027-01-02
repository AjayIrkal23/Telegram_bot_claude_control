"""The rows of what goes out and comes in (contracts 10.3, 10.4): the address seen from outside, ping, ports, the record
of the traffic, who uses the line and the speed test. curl, ss and the kernel's counters are the proof."""
import json

from vpc.tests.machines.case import Case, keep, says, sh, until
from vpc.tests.machines.cases.network import long_ask
from vpc.tests.machines.cases.overview import act, topic

_SPEED = "https://speed.cloudflare.com"
_KEPT = "cat /home/tester/.local/state/vpc/speed.json"


async def _ip(world):
    return await act(world, "net.public_ip")


async def _ip_proof(world, found):
    said = await sh(world.m, f"curl -s {_SPEED}/cdn-cgi/trace")
    keep(world, "proof.json", {"the app": found, "curl": said})
    says(said, rf"ip={found['ip']}\b")


async def _ping(world):
    return await act(world, "net.ping", {"host": "127.0.0.1"})


async def _ping_proof(world, found):
    said = await sh(world.m, "ping -c 2 127.0.0.1")
    keep(world, "proof.json", {"the app": found, "ping": said})
    assert found["received"] == found["sent"] > 0 and found["loss_pct"] == 0
    says(said, "2 received")


async def _history(world):
    await sh(world.m, f"curl -s -o /dev/null '{_SPEED}/__down?bytes=30000000'", timeout=200)

    async def look():
        found = await act(world, "net.history", {"iface": "ens3", "period": "hour"})
        return found if sum(row["rx"] for row in found["rows"]) >= 30_000_000 else None
    return await until("the record has the traffic", look, 150, 5)


async def _history_proof(world, found):
    counted = int(await sh(world.m, "cat /sys/class/net/ens3/statistics/rx_bytes"))
    total = sum(row["rx"] for row in found["rows"])
    keep(world, "proof.json", {"the app": total, "the card counted": counted})
    assert 30_000_000 <= total <= counted


async def _ports(world):
    return await act(world, "net.ports")


async def _ports_proof(world, found):
    said = await sh(world.m, "ss -Hltnp")
    keep(world, "proof.json", {"the app": found["rows"], "ss": said})
    mine = [row for row in found["rows"] if row["port"] == 22]
    assert mine and mine[0]["process"] == "sshd", found["rows"]
    says(said, r":22\s")


async def _netuse(world):
    await sh(world.m, "setsid -f sh -c 'for i in $(seq 20); do curl -s -o /dev/null "
                      f"\"{_SPEED}/__down?bytes=25000000\"; done' >/dev/null 2>&1")

    async def look():
        found = await topic(world, "netuse")
        down = found["other"]["down_bps"] + sum(app["down_bps"] for app in found["apps"])
        return found if down > 500_000 else None
    return await until("the download shows", look, 90, 2)


async def _netuse_proof(world, found):
    said = await sh(world.m, "ss -tnp state established | head -20")
    keep(world, "proof.json", {"the app": found, "ss": said})


async def _netuse_back(world):
    await sh(world.m, "pkill -f '__down?bytes=25000000'; true")


# --- the speed test, against the stand-in's server

async def _speed(world):
    return await long_ask(world, "speed.run")


async def _speed_proof(world, found):
    saved = json.loads(await sh(world.m, _KEPT))
    keep(world, "proof.json", {"the app": found, "kept": saved[:1]})
    assert found["down_mbps"] > 0 and found["up_mbps"] > 0 and saved[0]["time"] == found["time"]


async def _speed_history(world):
    found = await long_ask(world, "speed.run")
    return found, await act(world, "speed.history")


async def _speed_history_proof(world, got):
    found, history = got
    saved = json.loads(await sh(world.m, _KEPT))
    keep(world, "proof.json", {"the app": history, "kept": saved})
    assert history["rows"] == saved and saved[0]["time"] == found["time"]


async def _speed_topic(world):
    found = await long_ask(world, "speed.run")
    return found, await topic(world, "speed")


async def _speed_topic_proof(world, got):
    found, state = got
    saved = json.loads(await sh(world.m, _KEPT))
    keep(world, "proof.json", {"the topic": state, "kept": saved[:1]})
    assert state.get("result", {}).get("time") == found["time"] == saved[0]["time"], state


CASES = {
    "net.public_ip": Case(_ip, _ip_proof), "net.ping": Case(_ping, _ping_proof),
    "net.history": Case(_history, _history_proof), "net.ports": Case(_ports, _ports_proof),
    "topic.netuse": Case(_netuse, _netuse_proof, _netuse_back),
    "speed.run": Case(_speed, _speed_proof), "speed.history": Case(_speed_history, _speed_history_proof),
    "topic.speed": Case(_speed_topic, _speed_topic_proof),
}
