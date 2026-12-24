"""Jobs: of a function and of a program, their end, their rows, and that they outlive the browser."""
import asyncio
import os
from pathlib import Path

from test_agent_core_world import eventually, in_world

from vpc.agent.context import VpcError
from vpc.common.files import search_command


async def _search(ctx, args):
    argv, parse = search_command(args["root"], args["q"], args["content"])
    return {"job": ctx.jobs.command(f"Search {args['q']}", argv, parse)["id"]}


async def _du(ctx, args):
    async def work(job):
        for n in range(3):
            job.update(progress=n / 3, line=f"step {n}", rows=[{"n": n}])
            await asyncio.sleep(0)
        if args["path"] == "/many":
            job.update(rows=[{"n": n} for n in range(1500)])
            await asyncio.sleep(3600)
        if args["path"] == "/bad":
            raise VpcError("failed", "No permission.")
        if args["path"] == "/worse":
            raise RuntimeError("inside")
    return {"job": ctx.jobs.start("Sizes", work)["id"]}


JOBS = {"files": {"HANDLERS": {"files.search": _search, "files.du": _du}}}


async def _finished(b, job):
    message = await b.until(lambda m: m["t"] == "job" and m["job"]["id"] == job and m["job"]["state"] != "running")
    return message["job"]


@in_world(areas=JOBS)
async def test_a_job_of_a_program(w):
    for n in range(4):
        Path(w.dir, f"needle {n}").write_text("x")
    b, locked = await w.browser(unlocked=True), await w.browser("laptop")
    await b.ask("sub", topic="jobs")
    assert (await b.until(lambda m: m["t"] == "ev"))["data"] == {"rows": []}
    job = (await b.req("files.search", root=w.dir, q="needle", content=False))["data"]["job"]
    done = await _finished(b, job)
    assert {k: done[k] for k in ("title", "kind", "state", "progress", "root")} == {
        "title": "Search needle", "kind": "files.search", "state": "done", "progress": 1.0, "root": False}
    assert "rows" not in done                                   # they come with the topic
    rows = (await b.until(lambda m: m["t"] == "ev" and m["data"]["rows"][0]["state"] == "done"))["data"]["rows"]
    assert sorted(Path(row["path"]).name for row in rows[0]["rows"]) == [f"needle {n}" for n in range(4)]
    await locked.nothing(lambda m: m["t"] == "job", 0.1)
    assert not w.root.lines()


@in_world(areas=JOBS)
async def test_jobs_end_as_they_should(w):
    b = await w.browser(unlocked=True)

    async def one(path):
        return await _finished(b, (await b.req("files.du", path=path))["data"]["job"])
    assert (await one("/x"))["line"] == "step 2"
    many = await one("/many")
    assert (many["state"], many["line"]) == ("done", "More than 1,000")
    assert len(w.app.jobs.all[many["id"]]["rows"]) == 1000
    bad, worse = await one("/bad"), await one("/worse")
    assert (bad["state"], bad["line"]) == ("failed", "No permission.")
    assert worse["state"] == "failed" and "inside" not in worse["line"]
    # a program that is cancelled leaves nothing, and the browser may be long gone
    job = w.app.ctx.jobs.command("Sleep", ["/bin/sh", "-c", "echo began; sleep 300 & sleep 300"])
    await eventually(lambda: job["line"] == "began")
    group = await eventually(lambda: _group("sleep 300"))
    await b.req("job.cancel", id=job["id"])
    assert (await _finished(b, job["id"]))["state"] == "cancelled"
    await eventually(lambda: not _alive(group))
    assert (await b.req("job.cancel", id="nonsense"))["code"] == "not_found"
    failed = w.app.ctx.jobs.command("False", ["/bin/sh", "-c", "echo why it failed; exit 3"])
    await eventually(lambda: failed["state"] == "failed")
    assert failed["line"] == "why it failed"
    w.root.event("job", id="j9", title="Upgrade", kind="pkg.apt.upgrade", state="running", started=2**40, line="Get:1")
    await eventually(lambda: w.app.jobs.rows()[0]["id"] == "j9")
    assert w.app.jobs.rows()[0]["root"] is True
    assert (await b.req("job.cancel", id="j9"))["code"] == "not_found"          # that one is vpc-root's
    for _ in range(30):
        await one("/x")
    assert len(w.app.jobs.all) == 21                                            # 20 old ones and the running one


def _group(command: str) -> int | None:
    for entry in Path("/proc").iterdir():
        if entry.name.isdigit():
            try:
                if (entry / "cmdline").read_bytes().replace(b"\0", b" ").strip() == command.encode() \
                        and os.getsid(int(entry.name)) != os.getsid(0):
                    return os.getpgid(int(entry.name))
            except OSError:
                pass
    return None


def _alive(group: int) -> bool:
    try:
        os.killpg(group, 0)
        return True
    except ProcessLookupError:
        return False


@in_world(areas=JOBS)
async def test_a_job_survives_its_browser(w):
    b = await w.browser(unlocked=True)
    ctx, go = w.app.ctx, asyncio.Event()

    async def work(job):
        await go.wait()
    job = ctx.jobs.start("Copy", work)
    await b.close()
    await eventually(lambda: not w.app.sessions)
    w.root.unlocked.clear()
    w.root.event("lock_all")
    await asyncio.sleep(0.1)
    assert job["state"] == "running"
    b = await w.browser()
    await b.nothing(lambda m: m["t"] == "job", 0.1)
    await b.ask("unlock", seal={})
    assert (await b.kind("job"))["job"]["id"] == job["id"]      # the app that was opened again knows of it
    go.set()
    await eventually(lambda: job["state"] == "done")
