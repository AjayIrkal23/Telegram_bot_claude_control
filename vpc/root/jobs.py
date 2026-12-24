"""Long commands of root (contracts 12). Each runs in a transient unit vpc-job-<id>, whose program jobrun.py leaves the
output and the end in /run/vpc/jobs, so a job goes on when vpc-root is started again and is found there."""
import asyncio
import importlib
import json
import os
import re
import secrets
import signal
import sys
from pathlib import Path

from vpc.common import mask
from vpc.common.files.jobs import WORKER
from vpc.common.protocol import VpcError

from .runner import program

ROWS, ROWS_BYTES, AT_ONCE, KEPT, KEPT_FOR = 1000, 1 << 20, 8, 20, 3600
RUN = Path(__file__).resolve().with_name("jobrun.py")


class Job:
    def __init__(self, job_id: str, note: dict, parse=None):
        self.id, self.note, self.parse = job_id, note, parse
        self.state, self.progress, self.line = "running", None, ""
        self.rows: list[dict] = []
        self.size, self.at, self.rest, self.more = 0, 0, b"", False
        self.ended = 0.0

    def public(self) -> dict:
        out = {"id": self.id, "title": self.note["title"], "kind": self.note["kind"], "state": self.state,
               "progress": self.progress, "line": self.line, "started": self.note["started"], "root": True}
        return {**out, "rows": self.rows} if self.rows or self.parse else out


class Jobs:
    def __init__(self, core):
        self.core, self.config, self.clock = core, core.config, core.clock
        self.folder = self.config.run_dir / "jobs"
        self.folder.mkdir(parents=True, exist_ok=True, mode=0o700)
        self._all: dict[str, Job] = {}
        for path in sorted(self.folder.glob("j*.json")):
            self._find(path)

    def _find(self, path: Path) -> None:
        """A job of an earlier run of vpc-root: read from the start of its output."""
        try:
            note = json.loads(path.read_text())
            job = Job(path.stem, note, _load(note["parse"]))
            job.public()
        except (OSError, ValueError, KeyError, TypeError):
            path.unlink(missing_ok=True)
            return
        self._all[job.id] = job
        self.core.spawn(self._follow(job))

    def all(self) -> list[dict]:
        return [job.public() for job in self._all.values()]

    async def start(self, title: str, kind: str, argv: list[str], env: dict | None = None, parse=None) -> dict:
        """parse: a function of a module of ours, so that it is found again after a restart."""
        if sum(j.state == "running" for j in self._all.values()) >= AT_ONCE:
            raise VpcError("busy", "Too many jobs are running. Wait for one to end.")
        files = str(WORKER) in argv             # our own worker: in test mode it really runs, commands do not
        if not self.config.record and not files:
            program(argv[0])
        note = {"title": title[:200], "kind": kind, "argv": argv, "env": env or {}, "parse": _name(parse),
                "worker": files, "started": round(self.clock.wall())}
        job = Job("j" + secrets.token_hex(6), note, parse)
        path = self._write_note(job)
        me = ["/usr/bin/python3", "-I", "-B", str(RUN), str(self.folder), job.id]
        try:
            if self.config.record and not files:
                rc, out, err = self.core.runner.recorded(argv)
                (self.folder / f"{job.id}.out").write_text(out + err)
                (self.folder / f"{job.id}.rc").write_text(str(rc))
            elif self.config.record:
                child = await asyncio.create_subprocess_exec(sys.executable, *me[1:], start_new_session=True)
                self.core.spawn(child.wait())
            else:
                rc, _, err = await self.core.run(["systemd-run", f"--unit=vpc-job-{job.id}", "--collect", "--quiet",
                                                  "--service-type=exec", "--", *me])
                if rc != 0:
                    raise VpcError("failed", (err.strip().splitlines() or ["The job did not start."])[-1][:200])
        except BaseException:
            path.unlink(missing_ok=True)
            raise
        self._all[job.id] = job
        self.core.emit({"event": "job", **job.public()})
        self.core.spawn(self._follow(job))
        return job.public()

    def _write_note(self, job: Job) -> Path:
        path = self.folder / f"{job.id}.json"
        with open(os.open(path, os.O_WRONLY | os.O_CREAT | os.O_TRUNC | os.O_NOFOLLOW, 0o600), "w") as file:
            json.dump(job.note, file)
        return path

    async def _follow(self, job: Job) -> None:
        quiet = 0
        while job.state == "running":
            await asyncio.sleep(0.5)
            rc = self._rc(job)                  # before the output: what is there afterwards belongs to it
            changed = self._read(job, rc is not None)
            if job.more:
                self._end(job, "done", f"More than {len(job.rows):,}")
                await self._stop(job)
            elif rc is not None:
                self._end(job, "cancelled" if job.note.get("cancelled") else "done" if rc == 0 else "failed")
            elif changed:
                self.core.emit({"event": "job", **job.public()})
            quiet = 0 if changed else quiet + 1
            if job.state == "running" and quiet >= 20 and not await self._lives(job):
                quiet = 0
                if self._rc(job) is None:
                    self._end(job, "failed", "It was ended from outside.")

    def _rc(self, job: Job) -> int | None:
        try:
            return int((self.folder / f"{job.id}.rc").read_text())
        except (OSError, ValueError):
            return None

    def _read(self, job: Job, last: bool) -> bool:
        """New lines of the output: a dict that parse makes is a row, everything else is the progress text."""
        try:
            with open(self.folder / f"{job.id}.out", "rb") as file:
                file.seek(job.at)
                data = file.read()              # at most OUTPUT_MAX, which the program of the unit keeps to
        except OSError:
            return False
        job.at += len(data)
        *lines, job.rest = re.split(rb"[\r\n]+", job.rest + data)
        if last or len(job.rest) > 65536:
            lines, job.rest = [*lines, job.rest], b""
        changed = False
        for raw in lines:
            if not (text := raw.decode("utf-8", "replace").strip()) or job.more:
                continue
            changed, row = True, self._parsed(job, text)
            if not isinstance(row, dict):
                job.line = mask.command(text)[:300]
            elif len(job.rows) >= ROWS or job.size > ROWS_BYTES:
                job.more = True
            else:
                job.rows.append(row)
                job.size += len(text)
        return changed

    @staticmethod
    def _parsed(job: Job, text: str) -> dict | None:
        try:
            return job.parse(text) if job.parse else None
        except Exception:                       # a line that no longer looks as it used to is still a line
            return None

    def _pid(self, job: Job) -> int:
        """Test mode only, where there is no unit: the group of the job's program, 0 when it has gone."""
        try:
            pid = int((self.folder / f"{job.id}.pid").read_text())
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
        self._write_note(job)
        await self._stop(job)

    def _end(self, job: Job, state: str, line: str | None = None) -> None:
        if job.state != "running":
            return
        job.state, job.ended = state, self.clock.now()
        job.line = job.line if line is None else line
        job.progress = 1 if state == "done" else job.progress
        self.core.emit({"event": "job", **job.public()})

    def sweep(self) -> None:
        """Ended jobs are shown for an hour, the last twenty of them."""
        ended = [j for j in self._all.values() if j.state != "running"]
        for job in ended:
            if self.clock.now() - job.ended > KEPT_FOR or job in ended[:-KEPT]:
                del self._all[job.id]
                for path in self.folder.glob(f"{job.id}.*"):
                    path.unlink(missing_ok=True)


def _name(parse) -> str:
    if parse is None:
        return ""
    name = f"{parse.__module__}:{parse.__qualname__}"
    if not re.fullmatch(r"vpc\.[\w.]+:\w+", name):
        raise ValueError("parse has to be a plain function of a module of vpc")
    return name


def _load(name: str):
    if not name:
        return None
    module, _, function = name.partition(":")
    try:
        return getattr(importlib.import_module(module), function) if module.startswith("vpc.") else None
    except (ImportError, AttributeError):
        return None

