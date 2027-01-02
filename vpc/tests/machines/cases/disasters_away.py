"""The disasters in which a PC that runs the app cannot be reached (test-machines.md 5): asleep, and the front and
Telegram away. Those that happen on the PC itself stand in disasters.py."""
import re

from vpc.tests.machines.case import Case, chat, drawn, keep, pause, says, sh, until
from vpc.tests.machines.machine import USER

MINE = f"systemctl --user -M {USER}@"


async def linked(world, seconds: float = 60) -> None:
    async def there():
        return re.search(r"links to the server: +[1-9]", await sh(world.m, "vpc status"))
    await until("a link to the server", there, seconds, 2)


# ---- suspend

async def slept(world):
    await linked(world)
    await sh(world.m, "systemd-run -q --on-active=2 systemctl suspend")

    async def asleep():
        return (await world.m.qmp("query-status") or {}).get("status") == "suspended"
    await until("the suspend", asleep, 90, 1)
    await pause(20)
    await world.m.qmp("system_wakeup")


async def awake(world, _):
    said = await sh(world.m, "journalctl -b -k --no-pager | grep 'PM: suspend'")
    says(said, "suspend entry")
    await linked(world, 30)
    keep(world, "suspend.txt", said + "a link to the server within 30 s of waking\n")


# ---- the front and Telegram away

async def figures(world) -> dict:
    """Per service: how often systemd started it again, its memory and its open files."""
    out = {}
    for name, how in (("vpc-root", "systemctl"), ("claude-rc-bot", "systemctl"), ("vpc-agent", MINE)):
        shown = await sh(world.m, f"{how} show -p MainPID -p NRestarts -p MemoryCurrent {name}")
        found = dict(line.split("=", 1) for line in shown.splitlines())
        assert found.get("MainPID", "0") != "0", f"{name} does not run"
        files = await sh(world.m, f"ls /proc/{found['MainPID']}/fd | wc -l")
        out[name] = {"restarts": found["NRestarts"], "memory": int(found["MemoryCurrent"]), "files": int(files)}
    return out


async def away(world, minutes: float):
    await linked(world)
    before = await figures(world)
    started = (await sh(world.m, "date +%s")).strip()
    told = world.s.telegram
    await world.s.front.__aexit__()
    told.quiet(True)
    told.say("/status", world.s.who["owner"])               # older than five minutes when Telegram is back
    await pause(minutes * 60)
    await world.s.front.__aenter__()
    since = len(told.asked)
    told.quiet(False)
    try:
        await linked(world, 30)
        await drawn(world, since, "While no PC was on you sent", what="the /status of before", seconds=30)
        await chat(world, "/status", "Status", seconds=30)
    except AssertionError:                          # what the bot said and was told, for whoever reads the failure
        said = await sh(world.m, f"journalctl --since @{started} --no-pager -u claude-rc-bot | tail -40")
        calls = [f"{at:.0f} {method} {str(args.get('text', ''))[:80]}" for at, method, args in told.asked[since:]]
        keep(world, "bot-journal.txt", said + "\n".join(calls[:80]))
        raise
    return before, started


async def quiet_and_back(world, got, most: int = 300_000, memory: bool = False):
    before, started = got
    after = await figures(world)
    size = 0
    for of in ("-u vpc-root -u claude-rc-bot", "_SYSTEMD_USER_UNIT=vpc-agent.service"):
        size += int(await sh(world.m, f"journalctl --since @{started} --no-pager {of} | wc -c"))
    keep(world, "figures.json", {"before": before, "after": after, "log bytes": size})
    assert size < most, f"the services wrote {size} bytes of log"
    for name, was in before.items():
        now = after[name]
        assert now["restarts"] == was["restarts"], f"{name} was started again"
        if memory:                                          # "what they were": a fifth and ten MB more at most
            assert now["memory"] <= was["memory"] * 1.2 + 10_000_000, f"{name}: {was} then {now}"
            assert now["files"] <= was["files"] + 5, f"{name}: {was} then {now}"


async def six_minutes(world):
    return await away(world, 6)


async def an_hour(world):
    return await away(world, 60)


async def the_same(world, got):
    await quiet_and_back(world, got, most=3_000_000, memory=True)


CASES: dict[str, Case] = {
    "disaster.suspend": Case(slept, awake, breaks=True),
    "disaster.server_away": Case(six_minutes, quiet_and_back, breaks=True),
    "disaster.server_away_long": Case(an_hour, the_same, breaks=True, soak=True, limit=5400),
}
