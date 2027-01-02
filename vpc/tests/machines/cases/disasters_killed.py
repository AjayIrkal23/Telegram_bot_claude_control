"""The setup broken off (test-machines.md 5): killed in each of its steps, and the power cut in steps 3, 4, 7 and 9
of a setup and of an update. Before it goes on there is a whole version or none, and both ways out end well. A watcher
inside the machine strikes when state.json names the step, so no step is missed because ssh was slow."""
import json
import shlex

from vpc.tests.machines import flows
from vpc.tests.machines.case import Case, keep, sh, until
from vpc.tests.machines.cases.disasters_setup import beyond_the_proposal
from vpc.tests.machines.flows import answers, differ, setup, state, works
from vpc.tests.machines.machine import USER

WATCHER = """import json, subprocess, sys, time
step, way = sys.argv[1], sys.argv[2]      # the number of a step, or the words with which the setup says it
while True:
    try:
        found = json.load(open("/var/lib/vpc-setup/state.json"))
    except (OSError, ValueError):
        found = {}
    if found.get("state") == "running" and (found.get("step", 0) >= int(step) if step.isdigit()
                                            else found.get("say") == step):
        break
    time.sleep(0.005)
json.dump(found, open("/run/vpc-test-struck.json", "w"))
if way == "cut":            # the power goes: what was not written to the disk yet is lost
    open("/proc/sysrq-trigger", "w").write("o")
    time.sleep(60)
subprocess.run(["systemctl", "kill", "-s", "KILL", "vpc-setup.service"], check=False)    # all of its processes
"""
STATE = "cat /var/lib/vpc-setup/state.json 2>/dev/null || echo '{}'"
WHOLE = ("if test -e /opt/vpc; then /usr/bin/python3 -I -B -c 'import sys; sys.path.insert(0, \"/opt/vpc\"); "
         "from pathlib import Path; from install.releasefile import release; "       # beside vpc/ there
         "print(\"whole\", release(Path(\"/opt/vpc\")).build)'; else echo none; fi")
STRUCK = "cat /run/vpc-test-struck.json 2>/dev/null || true"
LEFT = ("cat /var/lib/vpc-setup/state.json; ls -la /var/lib/vpc-setup /opt /opt/vpc 2>&1; "
        "tail -n 40 /var/lib/vpc-setup/setup.log; tail -n 30 ~tester/setup-run.log; "
        "journalctl -u vpc-setup -n 40 --no-pager; true")
BUSY = "pgrep -f 'vpc-answers[.]json|/install/main[.]py' >/dev/null && echo busy || true"


async def watch(world, step: int | str, way: str) -> None:
    await sh(world.m, f"cat >/run/vpc-test-watch.py <<'E'\n{WATCHER}E\nrm -f /run/vpc-test-struck.json; sync; "
                      "systemctl stop vpc-test-watch 2>/dev/null; systemctl reset-failed vpc-test-watch 2>/dev/null; "
                      "systemd-run -q --collect --unit=vpc-test-watch /usr/bin/python3 /run/vpc-test-watch.py "
                      f"{shlex.quote(str(step))} {way}")


async def struck(world) -> dict | None:
    """Waits for the kill. None: the run ended before the step was seen."""
    async def there():
        if found := (await sh(world.m, STRUCK)).strip():
            return json.loads(found)
        if (await sh(world.m, BUSY)).strip():
            return None
        found = (await sh(world.m, STRUCK)).strip()      # the watcher may have struck between the two looks
        return json.loads(found) if found else "ended"
    found = await until("the kill", there, 600, 1)

    async def quiet():
        return not (await sh(world.m, BUSY)).strip()
    await until("the end of the program that was killed", quiet, 300, 2)
    if found == "ended":
        return None
    if json.loads(await sh(world.m, STATE)).get("state") == "done":      # nothing was broken off
        assert found["step"] >= found["of"], f"step {found['step']}: the kill did not strike, the setup ran to its end"
        return None                                                     # the last step was over before the kill came
    return found


async def whole(world) -> str:
    said = (await sh(world.m, WHOLE)).strip()
    assert said == "none" or said.startswith("whole "), f"half a version: {said!r}"
    return said


def pins(world) -> dict:
    return {"pin": world.s.who["pin"], "login": {"how": "later"}}


async def killed(world):
    """◷: at each step once [Put everything back] and once [Go on]."""
    await flows.opened(world)
    clean, out, step, last = await state(world.m), [], 1, 1
    while step <= last:
        for way in ("back", "resume"):
            await watch(world, step, "kill")
            await flows.started(world, answers(world))
            try:
                row = await one_way(world, clean, step, way)
            except AssertionError:                      # what lies there, for whoever reads the failure
                keep(world, "left.txt", f"step {step}, {way}\n{await sh(world.m, LEFT)}")
                raise
            last = max(last, (row["struck"] or {}).get("of", 0))
            out.append(row)
            keep(world, "steps.json", out)
        step += 1
    return out


async def one_way(world, clean: dict, step: int, way: str) -> dict:
    """The run that just began is killed at this step, then put back or gone on with."""
    found = await struck(world)
    row = {"step": step, "way": way, "struck": found}
    if found:
        row["before"] = await whole(world)
        keep(world, "struck.json", row)
        await setup(world, f"--{way}", given=pins(world) if way == "resume" else {},
                    code=3 if way == "back" else 0)      # 28.2: he stopped it, so 3
    if way == "back" and found:                         # the note of the first check was written by the questions
        row["left"] = beyond_the_proposal(differ(clean, await state(world.m)))
    else:
        await works(world)
        await setup(world, "--remove", "--purge")
        row["left"] = differ(clean, await state(world.m), stays=())
        await flows.opened(world)                       # the removal took the program too
    return row


async def both_ways(world, out):
    keep(world, "steps.json", out)
    assert out and out[0]["struck"] and all(row["struck"] for row in out if row["step"] < out[-1]["step"]), \
        "a step was never struck"      # step 1 too: a watcher that does not work leaves the list there
    for row in out:
        assert not row["left"], f"step {row['step']}, {row['way']}: {row['left'][:8]}"


async def cut_at(world, step: int, start) -> dict:
    """The power goes at this step of the run that `start` begins; what is there after the start."""
    await watch(world, step, "cut")
    await start()
    await world.m.ends(600)
    await world.m.start()
    found = json.loads(await sh(world.m, "cat /var/lib/vpc-setup/state.json") or "{}")
    return {"step": step, "found": found, "before": await whole(world)}


async def power_cut(world):
    await flows.opened(world)
    out = {"setup": [], "update": []}
    for step in (3, 4, 7, 9):
        row = await cut_at(world, step, lambda: flows.started(world, answers(world)))
        await setup(world, "--resume", given=pins(world))
        await works(world)
        out["setup"].append(row)
        keep(world, "cuts.json", out)
        if step != 9:
            await setup(world, "--remove", "--purge")
            await flows.opened(world)
    for number, step in enumerate((3, 4, 7, 9), 1):
        deb = flows.newer(build=f"2099-01-0{number}.1")
        await world.m.put(deb, f"/root/{deb.name}")

        async def update():                             # the package's own script starts the update after apt
            await sh(world.m, "systemd-run -q --collect --unit=vpc-test-install "
                              f"apt-get install -y -q /root/{deb.name}")
        row = await cut_at(world, step, update) | {"build": f"2099-01-0{number}.1"}
        row["running"] = await works(world)
        await setup(world, "--resume", given=pins(world))
        row["after"] = await whole(world)
        await works(world)
        out["update"].append(row)
        keep(world, "cuts.json", out)
    return out


async def one_whole_version(world, out):
    keep(world, "cuts.json", out)
    assert len(out["setup"]) == len(out["update"]) == 4, "not every cut was done"
    for row in out["setup"] + out["update"]:
        assert row["found"].get("state") in ("running", "broken"), f"step {row['step']}: nothing to go on with"
    for row in out["update"]:
        assert row["after"] == f"whole {row['build']}", f"step {row['step']}: {row['after']} after [Go on]"


CASES: dict[str, Case] = {
    "disaster.setup_killed": Case(killed, both_ways, needs="deb", breaks=True, soak=True, limit=7200),
    "disaster.setup_power_cut": Case(power_cut, one_whole_version, needs="deb", breaks=True, soak=True),
}
