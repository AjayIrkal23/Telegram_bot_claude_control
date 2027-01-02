"""The rows of notifications (contracts 19): the push stand-in gets each message, opens it with the browser's keys and
checks the signature, as the real services do. What it kept is the proof, beside devices.json in the machine."""
import asyncio
import hashlib
import json
from urllib.parse import urlsplit

from vpc.tests.data.transfer.onmachine import fresh, python
from vpc.tests.machines.case import Case, keep, sh, until
from vpc.tests.machines.cases.overview import act, again, secret_act
from vpc.tests.machines.device import Device
from vpc.tests.machines.machine import USER

GOOGLE = "https://fcm.googleapis.com"
PCS = "/etc/vpc/pcs.json"
LIST = r"""
import json, os, sys
own, other = sys.argv[1], sys.argv[2]
name = json.load(open("/etc/vpc/root.json"))["pc"]
peers = [{"name": name, "host": own, "shared": False}, {"name": "attic", "host": other, "shared": False}]
with open("/etc/vpc/pcs.json", "w") as file:
    json.dump({"origins": ["https://" + own], "peers": peers, "others": []}, file)
os.chmod("/etc/vpc/pcs.json", 0o644)
"""


async def subscribe(world, kinds: list[str]) -> dict:
    """As a browser does, at the push service of Chrome, whose name leads to the stand-in here."""
    await fresh(world)
    service = world.s.push
    made = service.subscribe((await act(world, "push.get"))["key"])
    path = urlsplit(made["endpoint"]).path
    service._browsers[f"/fcm{path}"] = service._browsers[path]     # the address of the real service lies below /fcm
    service.url = GOOGLE
    sub = made | {"endpoint": f"{GOOGLE}/fcm{path}"}
    await secret_act(world, "push.set", {"kinds": kinds}, sub)
    return sub


async def pushed(world, since: int, tag: str, needle: str, seconds: float = 60) -> dict:
    async def look():
        return next((one for one in world.s.push.shown()[since:]
                     if tag in one["tag"] and needle in one["body"]), None)
    return await until(f"a notification with {needle!r}", look, seconds, 1)


async def entry(world) -> list:
    said = await sh(world.m, "cat /var/lib/vpc/devices.json")
    found = json.loads(said)
    rows = found.get("devices", found) if isinstance(found, dict) else found
    return [one.get("push") for one in (rows.values() if isinstance(rows, dict) else rows)]


async def _get(world):
    await fresh(world)
    return await act(world, "push.get")


async def _get_proof(world, found):
    said = await python(world, "import base64\nfrom cryptography.hazmat.primitives import serialization as s\n"
                               "key = s.load_pem_private_key(open('/var/lib/vpc/push_key.pem','rb').read(), None)\n"
                               "raw = key.public_key().public_bytes(s.Encoding.X962, s.PublicFormat.UncompressedPoint)\n"
                               "print(base64.urlsafe_b64encode(raw).decode().rstrip('='))", user="root")
    mode = (await sh(world.m, "stat -c '%a %U' /var/lib/vpc/push_key.pem")).strip()
    keep(world, "push.json", {"the app": found, "key on disk": mode})
    assert found["key"] == said.strip() and mode == "600 root"
    assert {"access", "change", "job", "disk"} <= {one["kind"] for one in found["all"]}


async def _set(world):
    sub = await subscribe(world, ["job", "disk"])
    return sub, await act(world, "push.get")


async def _set_proof(world, got):
    sub, found = got
    kept = await entry(world)
    keep(world, "push.json", {"the app": found, "devices.json": kept})
    assert found["sub"] == hashlib.sha256(sub["endpoint"].encode()).hexdigest()[:16]
    assert sorted(found["kinds"]) == ["disk", "job"] and any(one and one["sub"] == sub for one in kept)


async def _off(world):
    sub = await subscribe(world, ["job"])
    await act(world, "push.off")
    return sub, await act(world, "push.get")


async def _off_proof(world, got):
    sub, found = got
    kept = await entry(world)
    keep(world, "push.json", {"the app": found, "devices.json": kept})
    assert found["sub"] is None and not any(one and one.get("sub") == sub for one in kept)


async def _test(world):
    await subscribe(world, ["job"])
    since = len(world.s.push.kept)
    await act(world, "push.test")
    return await pushed(world, since, "", "This is a test from")


async def _test_proof(world, note):
    pc, host = world.s.who["pc"], world.s.who["host"]
    keep(world, "note.json", note)
    assert note["title"] == pc and note["body"] == f"This is a test from {pc}."
    assert note["navigate"].startswith(f"https://{host}/"), "it does not open the page of this PC"
    async with world.d.http.get(world.d.url(note["navigate"].removeprefix(f"https://{host}"))) as answer:
        page = await answer.text()
    assert answer.status == 200 and "<div id=" in page, "what a tap on it opens is not the page"


async def _access(world):
    """Another device gets in: the one that subscribed is told."""
    await subscribe(world, ["access"])
    since = len(world.s.push.kept)
    async with Device(world.s, world.s.who["host"]) as other:
        from vpc.tests.machines.bench import pair_code
        await other.pair(await pair_code(world.m))
    return await pushed(world, since, ":paired", "")


async def _access_proof(world, note):
    keep(world, "note.json", note)
    assert note["title"] == world.s.who["pc"] and note["actions"][0]["action"] == "lock"


async def _change(world):
    """A setting with a way back that nobody keeps goes back after 60 s."""
    await subscribe(world, ["change"])
    before = (await sh(world.m, "gsettings get org.gnome.desktop.interface text-scaling-factor", USER)).strip()
    since = len(world.s.push.kept)
    answer = await act(world, "settings.set", {"id": "a.text", "value": json.dumps(1.25)})
    assert answer["change"]["id"]
    return before, await pushed(world, since, ":change", "", 150)


async def _change_proof(world, got):
    before, note = got
    now = (await sh(world.m, "gsettings get org.gnome.desktop.interface text-scaling-factor", USER)).strip()
    keep(world, "note.json", {"note": note, "before": before, "now": now})
    assert now == before, "it was not taken back"


async def _job(world):
    """A command of a minute in a terminal that nobody looks at."""
    await subscribe(world, ["job"])
    for _ in range(7):                                  # vpc-agent asks every 30 s what is wanted
        await asyncio.sleep(5)
        await act(world, "push.get")                    # and his phone reads all the while: an unread socket is cut
    since = len(world.s.push.kept)
    ident = (await act(world, "term.new", {"title": "long work", "cols": 80, "rows": 24}))["id"]
    await sh(world.m, f"tmux -L vpc-term send-keys -t ={ident}: 'sleep 65' Enter", USER)
    return await pushed(world, since, f":term:{ident}", "sleep", 200)


async def _job_proof(world, note):
    keep(world, "note.json", note)
    assert note["body"] == "sleep in long work has ended."


async def _disk(world):
    free = int((await sh(world.m, "df -B1 --output=avail / | tail -1")).strip())
    fill = max(free - (8 << 30), 0)
    await sh(world.m, f"fallocate -l {fill} /var/tmp/vpc-full.bin")
    await sh(world.m, "systemctl --user restart vpc-agent", USER)        # the watcher's five minutes begin now
    await again(world)
    await subscribe(world, ["disk"])
    since = len(world.s.push.kept)
    return await pushed(world, since, ":disk:/", "nearly full", 420)


async def _disk_proof(world, note):
    said = await sh(world.m, "df -h /")
    keep(world, "note.json", {"note": note, "df": said})
    assert note["body"].startswith("The disk / is nearly full: ") and note["body"].endswith(" free.")


async def _disk_undo(world):
    await sh(world.m, "rm -f /var/tmp/vpc-full.bin")


async def _away(world):
    """A second PC of the list answers (the stand-in front leads its name to this one), then it does not."""
    own = world.s.who["host"]
    await python(world, LIST, own, own, user="root")
    await again(world)
    await subscribe(world, ["away"])
    since = len(world.s.push.kept)
    await asyncio.sleep(90)                                             # one look has heard it
    await python(world, LIST, own, "attic.machines.internal", user="root")
    return await pushed(world, since, ":away:attic", "has not answered since", 420)


async def _away_proof(world, note):
    keep(world, "note.json", note)
    assert note["body"].startswith("attic has not answered since ")


async def _away_undo(world):
    await sh(world.m, f"rm -f {PCS}")


CASES = {
    "push.get": Case(_get, _get_proof), "push.set": Case(_set, _set_proof), "push.off": Case(_off, _off_proof),
    "push.test": Case(_test, _test_proof), "notify.access": Case(_access, _access_proof),
    "notify.change": Case(_change, _change_proof, not_here={"server": "a setting of the desktop"}),
    "notify.job": Case(_job, _job_proof), "notify.disk": Case(_disk, _disk_proof, _disk_undo),
    "notify.away": Case(_away, _away_proof, _away_undo, breaks=True),
}
