"""The rows of processes, jobs and changes with a way back (contracts 10.3, 10.4, 11)."""
from vpc.tests.machines.case import Case, keep, says, sh
from vpc.tests.machines.cases.overview import SERVER, act, again, change_state, job, one, refused, told
from vpc.tests.machines.machine import USER

# --- programs

_SLEEPER = "cp -f /bin/sleep /tmp/{name}; chmod 755 /tmp/{name}; setsid -f /tmp/{name} 600 >/dev/null 2>&1"


async def sleeper(world, user: str = USER, name: str = "vpc-test-nap") -> dict:
    """A program of `user`, found in the list as the page finds it."""
    await sh(world.m, _SLEEPER.format(name=name), user)
    found = await one(world, "procs", lambda r: r["name"] == name and r["user"] == user, {"q": name})
    return {"pid": found["pid"], "start": found["start"], "name": name}


def proc(action: str, more: dict, user: str, name: str, ask: str, becomes: str) -> Case:
    async def do(world):
        found = await sleeper(world, user, name)
        world.cache[action] = found["pid"]
        await act(world, action, {"pid": found["pid"], "start": found["start"]} | more)
        return found

    async def proof(world, found):
        said = await told(world.m, ask.format(pid=found["pid"]), becomes)
        keep(world, "proof.json", {"program": found, "the system says": said})

    async def undo(world):
        await sh(world.m, f"kill -9 {world.cache.pop(action)} 2>/dev/null; true")
    return Case(do, proof, undo)


async def _protected(world):
    found = await sleeper(world, USER, "gnome-session-x")
    args = {"pid": found["pid"], "start": found["start"], "sig": "term"}
    said = await refused(world, "proc.signal", args, "need_danger")
    await act(world, "proc.protected", args)
    return found, said


async def _protected_proof(world, got):
    found, said = got
    await told(world.m, f"kill -0 {found['pid']} 2>/dev/null && echo there || echo gone", "^gone")
    keep(world, "proof.json", {"refused before": said, "the program": found})


async def _procs(world):
    return await sleeper(world, "other", "vpc-test-nap")


async def _procs_proof(world, found):
    said = await sh(world.m, f"ps -o user=,comm= -p {found['pid']}")
    keep(world, "proof.json", {"row": found, "ps": said})
    says(said, r"^other\s+vpc-test-nap")
    await sh(world.m, f"kill {found['pid']}")


# --- jobs: work that goes on by itself, and Stop

async def _cancel(world):
    answer = await act(world, "files.search", {"root": "/", "q": "no-such-name-anywhere", "content": True})
    await act(world, "job.cancel", {"id": answer["job"]})
    return await job(world, answer, 30, "cancelled")


async def _cancel_root(world):
    answer = await act(world, "rfiles.search", {"root": "/", "q": "no-such-name-anywhere", "content": True})
    await act(world, "job.cancel_root", {"id": answer["job"]})
    return await job(world, answer, 30, "cancelled")


async def _cancel_proof(world, found):
    left = (await world.m.run("pgrep -af 'no-such-name-anywhere' | grep -v pgrep"))[1].strip()
    keep(world, "job.json", found)
    assert not left, f"the search still runs: {left}"


async def _jobs(world):
    answer = await act(world, "files.du", {"path": "/usr/share"})
    return await job(world, answer)


async def _jobs_proof(world, found):
    keep(world, "job.json", found)
    assert found["kind"] == "files.du" and found["rows"] and found["progress"] == 1.0


# --- changes with a way back: Keep and Undo

_DWELL = "gsettings get org.gnome.desktop.a11y.mouse dwell-click-enabled"


async def _dwell(world, decide: str):
    before = (await sh(world.m, _DWELL, USER)).strip()
    value = "false" if before == "true" else "true"
    answer = await act(world, "settings.set", {"id": "a.dwell", "value": value})
    change = answer["change"]
    await change_state(world, change["id"], ("pending",))
    assert (await sh(world.m, _DWELL, USER)).strip() == value, "the change was not made"
    await act(world, decide, {"id": change["id"]})
    await change_state(world, change["id"], ("kept", "reverted", "cancelled"))
    return before, value


def agent_change(decide: str, stays: bool) -> Case:
    async def do(world):
        return await _dwell(world, decide)

    async def proof(world, found):
        before, value = found
        wanted = value if stays else before
        said = await told(world.m, _DWELL, f"^{wanted}", USER)
        keep(world, "proof.json", {"before": before, "set": value, "after " + decide: said})

    async def undo(world):
        await sh(world.m, "gsettings reset org.gnome.desktop.a11y.mouse dwell-click-enabled", USER)
    return Case(do, proof, undo, dict(SERVER))


_HOSTS = "grep -c vpc-change-test /etc/hosts || true"


def root_change(decide: str, stays: bool) -> Case:
    async def do(world):
        answer = await act(world, "net.hosts.set", {"add": ["10.9.9.9 vpc-change-test"]})
        change = answer["change"]
        await change_state(world, change["id"], ("pending",))
        await told(world.m, _HOSTS, "^1")
        await again(world)
        await act(world, decide, {"id": change["id"]})
        return await change_state(world, change["id"], ("kept", "reverted", "cancelled"))

    async def proof(world, found):
        said = await told(world.m, _HOSTS, "^1" if stays else "^0")
        keep(world, "proof.json", {"change": found, "lines in /etc/hosts": said})

    async def undo(world):
        await sh(world.m, "sed -i '/vpc-change-test/d' /etc/hosts")
    return Case(do, proof, undo)


CASES = {
    "topic.procs": Case(_procs, _procs_proof), "topic.jobs": Case(_jobs, _jobs_proof),
    "proc.signal": proc("proc.signal", {"sig": "term"}, USER, "vpc-test-nap",
                        "kill -0 {pid} 2>/dev/null && echo there || echo gone", "^gone"),
    "proc.signal_any": proc("proc.signal_any", {"sig": "kill"}, "other", "vpc-test-nap",
                            "kill -0 {pid} 2>/dev/null && echo there || echo gone", "^gone"),
    "proc.protected": Case(_protected, _protected_proof),
    "proc.nice": proc("proc.nice", {"nice": 7}, USER, "vpc-test-nap", "ps -o ni= -p {pid}", r"^\s*7\b"),
    "proc.nice_any": proc("proc.nice_any", {"nice": -5}, "other", "vpc-test-nap", "ps -o ni= -p {pid}", r"^\s*-5\b"),
    "proc.ionice": proc("proc.ionice", {"class": "idle"}, USER, "vpc-test-nap", "ionice -p {pid}", "^idle"),
    "job.cancel": Case(_cancel, _cancel_proof), "job.cancel_root": Case(_cancel_root, _cancel_proof),
    "change.keep": agent_change("change.keep", True), "change.undo": agent_change("change.undo", False),
    "change.keep_root": root_change("change.keep_root", True),
    "change.undo_root": root_change("change.undo_root", False),
}
