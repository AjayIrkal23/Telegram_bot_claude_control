"""Long commands of root (contracts 12). Each runs in a transient unit vpc-job-<id>, whose program jobrun.py leaves the
output and the end in /run/vpc/jobs, so a job goes on when vpc-root is started again and is found there. While it runs
its note lies in /var/lib/vpc/jobs too: /run is empty after a power cut, and the job is listed as failed all the same."""
import asyncio
import json
import os
import secrets
import signal
import sys
from contextlib import suppress
from pathlib import Path

from vpc.common.files.jobs import WORKER
from vpc.common.files.paths import explain, keep_name
from vpc.common.protocol import VpcError

from .job import Job, name_of, named
from .runner import program

AT_ONCE, KEPT, KEPT_FOR = 8, 20, 3600
RUN = Path(__file__).resolve().with_name("jobrun.py")


class Jobs:
    def __init__(self, core):
        self.core, self.config, self.clock = core, core.config, core.clock
        self.folder = self.config.run_dir / "jobs"
        self.kept = self.config.state_dir / "jobs"          # the notes of running jobs, on the disk
        for folder in (self.folder, self.kept):
            folder.mkdir(parents=True, exist_ok=True, mode=0o700)
        self._all: dict[str, Job] = {}
        self._starting = 0
        for path in self.kept.glob("j*.json"):
            if not (self.folder / path.name).exists():
                self._broken_off(path)
        for path in sorted(self.folder.glob("j*.json")):
            self._find(path)

    def _broken_off(self, kept: Path) -> None:
        """The PC went off under this job: it goes back into the run folder as one that has ended."""
        with suppress(OSError, ValueError, TypeError):
            note = json.loads(kept.read_text()) | {"off": True}
            (self.folder / f"{kept.stem}.rc").write_text("-1")
            (self.folder / kept.name).write_text(json.dumps(note))
        with suppress(OSError):
            kept.unlink()

    def _find(self, path: Path) -> None:
        """A job of an earlier run of vpc-root: read from the start of its output. One that has ended is not shown as
        running first: it would hold a place, and its end would be news a second time."""
        try:
            note = json.loads(path.read_text())
            job = Job(path.stem, note, named(note["parse"]))
            job.public()
        except (OSError, ValueError, KeyError, TypeError):
            self._drop(path.stem)
            return
        self._all[job.id] = job
        if (end := self._file(job, "rc")).exists():
            self._look(job)
            job.ended -= max(0, self.clock.wall() - end.stat().st_mtime)
        if job.state == "running":
            self.core.spawn(self._follow(job))

    def _file(self, job: Job, kind: str) -> Path:
        return self.folder / f"{job.id}.{kind}"

    def _drop(self, job_id: str) -> None:
        for path in self.folder.glob(f"{job_id}.*"):
            path.unlink(missing_ok=True)
        self._forget(job_id)

    def _forget(self, job_id: str) -> None:
        with suppress(OSError):
            (self.kept / f"{job_id}.json").unlink()

    def each(self):
        for job in list(self._all.values()):
            yield job.public()

    def all(self) -> list[dict]:
        return list(self.each())

    async def start(self, title: str, kind: str, argv: list[str], env: dict | None = None, parse=None) -> dict:
        """parse: a function of a module of ours, so that it is found again after a restart."""
        if self._starting + sum(j.state == "running" for j in self._all.values()) >= AT_ONCE:
            raise VpcError("busy", "Too many jobs are running. Wait for one to end.")
        files = str(WORKER) in argv             # our own worker: in test mode it really runs, commands do not
        if not self.config.record and not files:
            program(argv[0])
        note = {"title": title[:200], "kind": kind, "argv": argv, "env": env or {}, "parse": name_of(parse),
                "worker": files, "started": round(self.clock.wall())}
        job = Job("j" + secrets.token_hex(6), note, parse)
        me = ["/usr/bin/python3", "-I", "-B", str(RUN), str(self.folder), job.id]
        self._starting += 1             # counted before the first await: two at once cannot both take the last place
        try:
            self._write_note(job)
            if self.config.record and not files:
                rc, out, err = self.core.runner.recorded(argv)
                self._file(job, "out").write_text(out + err)
                self._file(job, "rc").write_text(str(rc))
            elif self.config.record:
                child = await asyncio.create_subprocess_exec(sys.executable, *me[1:], start_new_session=True)
                self.core.spawn(child.wait())
            else:
                rc, _, err = await self.core.run(["systemd-run", f"--unit=vpc-job-{job.id}", "--collect", "--quiet",
                                                  "--service-type=exec", "--", *me])
                if rc != 0:
                    raise VpcError("failed", (err.strip().splitlines() or ["The job did not start."])[-1][:200])
        except BaseException as error:
            self._drop(job.id)
            if isinstance(error, OSError):
                raise explain(error) from None
            raise
        finally:
            self._starting -= 1
        self._all[job.id] = job
        self.core.emit({"event": "job", **job.public()})
        self.core.spawn(self._follow(job))
        return job.public()

    def _write_note(self, job: Job) -> None:
        """Whole or not at all: a job whose note is cut is not found again."""
        def into(folder: Path) -> None:
            new = folder / f"{job.id}.new"
            with open(os.open(new, os.O_WRONLY | os.O_CREAT | os.O_TRUNC | os.O_NOFOLLOW, 0o600), "w") as file:
                json.dump(job.note, file)
                file.flush()
                os.fsync(file.fileno())     # else a power cut soon after leaves the name with nothing in it
            os.replace(new, folder / f"{job.id}.json")
            entry = os.open(folder, os.O_RDONLY | os.O_DIRECTORY)
            try:
                keep_name(entry)
            finally:
                os.close(entry)
        into(self.folder)
        if job.state == "running":
            with suppress(OSError):         # a full disk: the job runs all the same, only a power cut would forget it
                into(self.kept)

    async def _follow(self, job: Job) -> None:
        quiet = 0
        while job.state == "running":
            await asyncio.sleep(0.5)
            quiet = 0 if self._look(job) else quiet + 1
            if job.more:
                await self._stop(job)
            if job.state == "running" and quiet >= 20 and not await self._lives(job):
                quiet = 0
                if self._rc(job) is None:
                    cancelled = job.note.get("cancelled")       # by a vpc-root that is no more, and then it was killed
                    self._end(job, *(["cancelled"] if cancelled else ["failed", "It was ended from outside."]))

    def _look(self, job: Job) -> bool:
        """Takes in what is new and whether it has ended. Returns whether anything was new."""
        rc = self._rc(job)                      # before the output: what is there afterwards belongs to it
        changed = job.read(self._file(job, "out"), rc is not None)
        if job.more:
            self._end(job, "done", f"More than {len(job.rows):,}")
        elif rc is not None:
            self._end(job, "cancelled" if job.note.get("cancelled") else "done" if rc == 0 else "failed",
                      "Stopped because the PC went off." if job.note.get("off") else None)
        elif changed:
            self.core.emit({"event": "job", **job.public()})
        return changed

    def _rc(self, job: Job) -> int | None:
        try:
            return int(self._file(job, "rc").read_text())
        except (OSError, ValueError):
            return None

    def _pid(self, job: Job) -> int:
        """Test mode only, where there is no unit: the group of the job's program, 0 when it has gone."""
        try:
            pid = int(self._file(job, "pid").read_text())
            os.kill(pid, 0)
            return pid
        except (OSError, ValueError):
            return 0

    async def _lives(self, job: Job) -> bool:
        if self.config.record:
            return self._pid(job) > 0
        try:
            _, out, _ = await self.core.run(["systemctl", "is-active", f"vpc-job-{job.id}.service"])
        except VpcError:
            return True
        return out.strip() in ("active", "activating", "deactivating", "reloading")

    async def _stop(self, job: Job) -> None:
        """SIGTERM to all of it; systemd kills what is left."""
        if self.config.record:
            if pid := self._pid(job):
                os.killpg(pid, signal.SIGTERM)
        else:
            try:
                await self.core.run(["systemctl", "stop", f"vpc-job-{job.id}.service"], timeout=120)
            except VpcError:
                pass

    async def cancel(self, job_id: str) -> None:
        job = self._all.get(job_id)
        if not job:
            raise VpcError("not_found", "That job is not known any more.")
        if job.state != "running":
            raise VpcError("refused", "That job has ended.")
        self._end(job, "cancelled")
        job.note["cancelled"] = True            # also for a vpc-root that is started again and finds it
        try:
            self._write_note(job)
        except OSError:
            pass                                # a full disk: the command has to end all the same
        await self._stop(job)

    def _end(self, job: Job, state: str, line: str | None = None) -> None:
        if job.state != "running":
            return
        job.state, job.ended = state, self.clock.now()
        job.line = job.line if line is None else line
        job.progress = 1 if state == "done" else job.progress
        self._forget(job.id)
        self.core.emit({"event": "job", **job.public()})

    def sweep(self) -> None:
        """Ended jobs are shown for an hour, the last twenty of them."""
        ended = sorted((j for j in self._all.values() if j.state != "running"), key=lambda j: j.ended)
        for job in ended:
            if self.clock.now() - job.ended > KEPT_FOR or job in ended[:-KEPT]:
                del self._all[job.id]
                self._drop(job.id)
