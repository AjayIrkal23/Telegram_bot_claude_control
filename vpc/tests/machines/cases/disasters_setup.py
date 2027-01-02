"""The disasters of the setup itself (test-machines.md 5), each on a PC of its own that gets the release.
`setup_killed` and `setup_power_cut` stand in disasters_killed.py."""
import json
import re

from vpc.tests.machines import flows, oldpc
from vpc.tests.machines.case import Case, Held, again, alone, keep, pause, says, sh, until
from vpc.tests.machines.cases.commands import devices
from vpc.tests.machines.cases.disasters import terminal, wrote
from vpc.tests.machines.cases.setup_changes import address, build, is_set_up, updated
from vpc.tests.machines.flows import HOME, answers, setup, works
from vpc.tests.machines.machine import USER

WRONG = f"{HOME}/.vpc-wrong"
HOLD = ("systemd-run -q --unit=vpc-test-apt /usr/bin/python3 -c 'import fcntl, time; "
        'f = open("/var/lib/dpkg/lock-frontend", "rb+"); fcntl.lockf(f, fcntl.LOCK_EX); time.sleep(900)\'')
LOG = f"cat {HOME}/setup-run.log 2>/dev/null || true"


async def paired(world):
    """His phone, paired with a PC that the case has set up itself."""
    from vpc.tests.machines.bench import pair_code
    from vpc.tests.machines.device import Device
    device = Device(world.s, await address(world))
    await device.__aenter__()

    async def in_():                                        # the certificate may not be there yet
        try:
            await device.pair(await pair_code(world.m))
            await device.unlock(world.s.who["pin"])
        except Exception:                                   # noqa: BLE001 - however it says not yet
            return False
        return True
    await until("his phone is paired", in_, 120, 3)
    return device


# ---- an update over the version before, then one whose page does not start

async def two_updates(world):
    await is_set_up(world)
    world.d = await paired(world)
    term = await terminal(world, "before-the-update")
    count = await devices(world)
    good = await updated(world)
    await again(world)
    await wrote(world, term, "before-the-update-42")
    broken = await updated(world, broken=True, build="2030-02-01.1")
    return term, count, good, broken


async def lived_through(world, got):
    term, count, good, broken = got
    try:
        keep(world, "last.json", {"good": good, "broken": broken})
        assert good.get("ok") is True and broken.get("ok") is False, f"good {good}, broken {broken}"
        assert await build(world) == flows.LATER, "the version that does not start stayed"
        await works(world)
        await again(world)                                  # his phone is still paired
        await wrote(world, term, "before-the-update-42")
        assert await devices(world) == count
    finally:
        await world.d.__aexit__(None, None, None)           # this phone is the case's own


# ---- removal, with and without --purge

async def removals(world):
    """The app, the bot alone, and the app with --purge, over the bot of today where the owner has allowed it, else over
    a plain PC; what each leaves."""
    others = ""
    if oldpc.old_bot_allowed():
        await oldpc.like_this_pc(world)
        others = await oldpc.others(world.m)
    await world.s.prepare(world.m)                          # the test's own files are in the first state too
    first = await flows.state(world.m)
    out, pin_kept = [], False
    for app, purge in ((True, False), (False, False), (True, True)):
        await flows.opened(world)
        given = answers(world, app=app)
        if pin_kept:                    # adding-a-pc.md 3: a PIN that a removal left stays, and none is taken
            given.pop("pin", None)
        await setup(world, given=given)
        await setup(world, "--remove", *(["--purge"] if purge else []))
        pin_kept = not purge and (pin_kept or app)
        changed = ""
        if oldpc.old_bot_allowed():
            await oldpc.alive_old(world)
            if (now := await oldpc.others(world.m)) != others:
                changed = f"{others}---\n{now}"
        left = flows.differ(first, await flows.state(world.m), stays=() if purge else flows.STAYS)
        ours = await sh(world.m, "dpkg-query -W -f='${Status}' docketrun-assist 2>/dev/null || echo not-there")
        out.append({"app": app, "purge": purge, "left": left, "package": ours.strip(), "others": changed})
    return out


async def nothing_left(world, got):
    keep(world, "left.json", got)
    assert len(got) == 3
    for one in got:
        assert one["package"] and one["package"] != "install ok installed", f"the package stayed: {one}"
        assert not one["left"], f"app {one['app']}, purge {one['purge']}: {one['left'][:8]}"
        assert not one.get("others"), f"app {one['app']}, purge {one['purge']}: not ours changed:\n{one['others']}"
    if not oldpc.old_bot_allowed():
        raise Held("the three removals leave nothing (left.json); that the bot of before works on is not tried: it "
                   "needs the old bot in a test machine, and that needs the owner's yes")


# ---- troubles in the middle of a setup

# contracts 28.2: until [Install] the front key waits here, his alone, so that a program that was closed proposes the
# same address again. A refused run may keep that and nothing else.
PROPOSAL = {f"+ files: 600 {USER}:{USER} f {HOME}/.config/vpc/setup-front.json",
            f"+ files: 755 {USER}:{USER} d {HOME}/.config/vpc"}


def beyond_the_proposal(lines: list[str]) -> list[str]:
    return [one for one in lines if one not in PROPOSAL]


async def refused(world, run: str, given: dict) -> str:
    """A run that cannot start; what it says. The file of answers is written before the trouble."""
    there = await flows.give(world.m, given)
    rc, out, error = await world.m.run(f"{run} --answers {there} 2>&1", user=USER, timeout=900)
    assert rc == 2, f"the setup ended with {rc}: {(out + error)[-400:]}"
    return out


async def held_apt(world) -> str:
    """apt is held by another program: the setup says so and goes on when it is free."""
    await sh(world.m, HOLD)
    await flows.started(world, answers(world))

    async def said():
        return "Another program is installing packages" in await sh(world.m, LOG)
    await until("that apt is busy", said, 300, 3)
    await sh(world.m, "systemctl stop vpc-test-apt")

    async def done():
        return json.loads(await sh(world.m, "cat /var/lib/vpc-setup/state.json") or "{}").get("state") == "done"
    await until("the end of the setup", done, 900, 5)
    return await sh(world.m, LOG)


async def no_network(world) -> str:
    """The network is gone in the middle: the setup waits for it and says so."""
    await flows.started(world, answers(world))
    await flows.at_step(world, 2)
    await world.m.qmp("set_link", name="n0", up=False)
    await pause(180)                                        # ssh is away with the network
    await world.m.qmp("set_link", name="n0", up=True)

    async def done():
        return json.loads(await sh(world.m, "cat /var/lib/vpc-setup/state.json") or "{}").get("state") == "done"
    await until("the end of the setup", done, 900, 5)
    return await sh(world.m, LOG)


async def troubles(world):
    await flows.opened(world)
    before = await flows.state(world.m)
    out = {}
    await sh(world.m, f"printf '#!/bin/sh\\necho wrong\\n' > {WRONG}; chown {USER}:{USER} {WRONG}; chmod 700 {WRONG}")
    out["password"] = await refused(world, flows.RUN.replace(f"{HOME}/.vpc-askpass", WRONG), answers(world))
    there = await flows.give(world.m, answers(world))       # written while there is room
    await sh(world.m, "cat /dev/zero > /var/tmp/vpc-fill 2>/dev/null; sync; true", timeout=900)
    rc, said, _ = await world.m.run(f"{flows.RUN} --answers {there} 2>&1", user=USER, timeout=900)
    await sh(world.m, f"rm /var/tmp/vpc-fill {WRONG}")
    out["full"], out["full_rc"] = said, rc
    out["changed"] = beyond_the_proposal(flows.differ(before, await flows.state(world.m), stays=flows.STAYS))
    out["apt"] = await held_apt(world)
    await setup(world, "--remove", "--purge")
    await flows.opened(world)
    out["network"] = await no_network(world)
    return out


async def as_before(world, out):
    keep(world, "troubles.json", out)
    says(out["password"], "Without the administrator's password nothing can be installed")
    assert out["full_rc"] == 2, out["full"][-400:]
    says(out["full"], r"2 GB have to be free on /\. There are \d+ MB\.")
    assert not out["changed"], f"a refused run changed the PC: {out['changed'][:8]}"
    says(out["apt"], "Another program is installing packages. Waiting until it is done")
    says(out["network"], r"This PC has no network\. Waiting until \d\d:\d\d")
    await works(world)


# ---- the terminal of the setup closed in the middle

async def closed(world):
    await flows.opened(world)
    await flows.started(world, answers(world))
    await flows.at_step(world, 3)
    await sh(world.m, f"pkill -HUP -u {USER} -f install/main.py")           # the terminal goes; the run is not its own
    return await sh(world.m, f"runuser -u {USER} -- env HOME={HOME} timeout 900 script -qec '{flows.RUN} --text' "
                             "/dev/null < /dev/null || true", timeout=960)


async def ended_well(world, second):
    keep(world, "second-start.txt", second)
    state = json.loads(await sh(world.m, "cat /var/lib/vpc-setup/state.json") or "{}")
    assert state.get("state") == "done" and state.get("say"), f"the run did not end by itself: {state}"
    says(second, re.escape(state["say"]))                   # the second start showed it to its end
    await works(world)


CASES: dict[str, Case] = {
    "disaster.update": alone(two_updates, lived_through),
    "disaster.removal": alone(removals, nothing_left),
    "disaster.setup_troubles": alone(troubles, as_before, limit=1800),     # three setups and 3 min without net
    "disaster.setup_closed": alone(closed, ended_well),
}
