"""The disasters that two hands or a greedy program make (test-machines.md 5): the same thing from two phones at once, and
a program that eats all the memory."""
import asyncio

from vpc.tests.machines import flows
from vpc.tests.machines.case import Case, again, keep, says, sh, until
from vpc.tests.machines.cases.disasters import DEMO, DNS, connection, dns
from vpc.tests.machines.cases.disasters_away import figures
from vpc.tests.machines.cases.disasters_setup import paired
from vpc.tests.machines.flows import HOME
from vpc.tests.machines.machine import USER

SESSIONS = f"env HOME={HOME} tmux -L claude-rc list-sessions -F '#{{session_name}}'"
FILE = f"{DEMO}/both.txt"
# fills the memory to the last 300 MB, holds it while the page is read, then takes the rest
EATER = """import time
def free():
    return int(open('/proc/meminfo').read().split('MemAvailable:')[1].split()[0]) >> 10
held = []
while free() > 300:
    held.append(bytes([1]) * (16 << 20))
time.sleep(40)
while True:
    held.append(bytes([1]) * (16 << 20))
"""


async def two_phones(world, act: str, args: dict) -> list:
    """The same from both at once: what each was answered, or how each was refused."""
    return await asyncio.gather(world.d.act(act, args), world.d2.act(act, args), return_exceptions=True)


def told(answers: list) -> list[str]:
    """One word for each answer: `ok`, or the code of the refusal. Anything else is a failed case."""
    for one in answers:
        if isinstance(one, BaseException) and not hasattr(one, "code"):
            raise AssertionError(f"not answered and not refused: {one!r}")
    return [getattr(one, "code", "ok") if isinstance(one, BaseException) else "ok" for one in answers]


async def twice(world):
    world.d2 = await paired(world)
    try:
        started = await two_phones(world, "claude.open", {"name": "demo"})
        await sh(world.m, f"runuser -u {USER} -- sh -c 'echo once > {FILE}'")
        deleted = await two_phones(world, "files.delete", {"items": [FILE]})
        uuid, device = (await connection(world)).split(":")[:2]
        before = await dns(world, device)
        changed = await two_phones(world, "net.dns.set", {"uuid": uuid, "auto": False, "dns": [DNS]})
    finally:
        await world.d2.__aexit__(None, None, None)

    async def old():
        return await dns(world, device) == before
    await until("the old DNS address, nobody pressed Keep", old, 150, 2)
    return started, deleted, changed


async def one_wins(world, got):
    started, deleted, changed = got
    keep(world, "answers.json", {"start": [repr(one) for one in started], "delete": [repr(one) for one in deleted],
                                 "network": [repr(one) for one in changed]})
    assert told(started) == ["ok", "ok"], f"the start: {started}"
    running = (await sh(world.m, f"{SESSIONS} | grep -c demo || true", user=USER)).strip()
    assert running == "1", f"{running} sessions of demo after two starts"
    assert sorted(told(deleted)).count("ok") == 1, f"the deletion: {deleted}"
    says(await sh(world.m, f"test -e {FILE} && echo there || echo gone"), r"\Agone")
    assert sorted(told(changed)) == ["busy", "ok"], f"the change of the network: {changed}"


async def eaten(world):
    before = await figures(world)
    script = flows.scratch() / "eater.py"
    script.write_text(EATER)
    await world.m.put(script, "/var/tmp/vpc-eater.py")
    await sh(world.m, f"systemd-run -q --unit=vpc-test-eat -p User={USER} /usr/bin/python3 /var/tmp/vpc-eater.py")

    async def full():
        mem = (await world.d.topic("live") or {}).get("mem") or {}
        return mem if mem.get("used", 0) > 0.85 * mem.get("total", 1) else None
    seen = await until("the page says that the memory is full", full, 90, 3)

    async def killed():
        state = await sh(world.m, "systemctl show -p Result --value vpc-test-eat")
        return state.strip() == "oom-kill"
    await until("the kernel ends the program that eats", killed, 180, 3)
    return before, seen


async def ours_stay(world, got):
    before, seen = got
    after = await figures(world)
    log = await sh(world.m, "journalctl -b -k --no-pager | grep -i 'out of memory: killed' || true")
    keep(world, "memory.json", {"page": seen, "before": before, "after": after, "kernel": log})
    says(log, r"(?i)out of memory: killed process \d+ \(python3")
    for name, was in before.items():
        assert after[name]["restarts"] == was["restarts"], f"the kernel ended {name}"
    await again(world)
    assert (await world.d.topic("live") or {}).get("uptime_s"), "the app does not answer after it"


CASES: dict[str, Case] = {
    "disaster.two_devices": Case(twice, one_wins, breaks=True),
    "disaster.no_memory": Case(eaten, ours_stay, breaks=True),
}
