"""What vpc-root keeps of a job on the disk, so that one which a power cut broke off is listed as failed (contracts 29),
and a disk that takes no note of it."""

import os
import shutil
import signal

from vpc.common.files.jobs import parse
from vpc.root import jobs
from vpc.tests.fixtures.rootlab import browser, lab, scenario, telegram  # noqa: F401
from vpc.tests.test_root_core_jobs import job


@scenario
async def test_a_job_that_a_power_cut_broke_off_is_listed_as_failed(lab, tmp_path, monkeypatch):
    slow = tmp_path / "worker.py"
    slow.write_text("import time\ntime.sleep(60)")
    monkeypatch.setattr(jobs, "WORKER", slow)
    async with lab() as it:
        rctx = it.core.context(None, "rfiles.search")
        quick = await rctx.job("Refresh", ["apt-get", "update"])          # recorded: it has ended at once
        await it.settle(lambda: job(it, quick["id"])["state"] == "done")
        made = await rctx.job("Search", ["/usr/bin/python3", str(slow)], parse=parse)
        pid = it.core.jobs.folder / f"{made['id']}.pid"
        await it.settle(lambda: pid.exists() and pid.read_text())
        kept = it.core.config.state_dir / "jobs"                           # not in /run, which a start empties
        assert [path.name for path in kept.iterdir()] == [f"{made['id']}.json"]
        os.killpg(int(pid.read_text()), signal.SIGKILL)                    # the power goes: the program and /run
        shutil.rmtree(it.core.jobs.folder)
        for _ in range(2):                                                 # also after vpc-root is started once more
            await it.again()
            found = job(it, made["id"])
            assert (found["state"], found["line"]) == ("failed", "Stopped because the PC went off.")
            assert (found["title"], found["kind"]) == ("Search", "rfiles.search") and list(kept.iterdir()) == []
            assert [row["id"] for row in it.core.jobs.all()] == [made["id"]]


@scenario
async def test_the_note_of_a_job_is_on_the_disk_before_a_power_cut_can_take_it(lab, monkeypatch):
    """ext4 gives a new file its blocks late: without a sync the note of a job that just began is empty after a cut."""
    async with lab() as it:
        synced, real = [], jobs.os.fsync

        def fsync(fd):
            synced.append(os.readlink(f"/proc/self/fd/{fd}"))
            real(fd)
        monkeypatch.setattr(jobs.os, "fsync", fsync)
        made = await it.core.context(None, "pkg.apt.refresh").job("Refresh", ["apt-get", "update"])
        kept = it.core.config.state_dir / "jobs"
        assert [path for path in synced if path.startswith(str(kept))] == [f"{kept}/{made['id']}.new", str(kept)]


@scenario
async def test_a_job_runs_on_when_the_disk_takes_no_note_of_it(lab, monkeypatch):
    async with lab() as it:
        real = jobs.os.replace

        def full(source, target):
            if str(target).startswith(str(it.core.config.state_dir / "jobs")):
                raise OSError(28, "No space left on device")
            real(source, target)
        monkeypatch.setattr(jobs.os, "replace", full)
        made = await it.core.context(None, "pkg.apt.refresh").job("Refresh", ["apt-get", "update"])
        await it.settle(lambda: job(it, made["id"])["state"] == "done")
