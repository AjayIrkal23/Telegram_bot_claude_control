"""Jobs (contracts 12): work that goes on when the app is closed. The agent's own run here; those of vpc-root are only
known here, so that one list shows both."""
import asyncio
import logging
import secrets
from collections.abc import Callable

from ..common.protocol import VpcError
from .context import settled
from .dispatch import failure
from .env import end, start

log = logging.getLogger("vpc.agent")
ROWS = 1000
KEPT, WHOLE = 20, 3                     # finished jobs that stay in the list, and those that keep their rows
RUNNING = 16


class Job(dict):
    """The job as the app gets it. job.update(progress=0.5, line="…", rows=[…]) from the work itself; `rows` are the
    new ones. After 1,000 rows the job ends, well."""

    def __init__(self, jobs: "Jobs", kind: str, title: str):
        super().__init__(id="j" + secrets.token_hex(6), title=title, kind=kind, state="running", progress=None, line="",
                         rows=[], started=int(jobs.app.clock.now()), root=False)
        self._jobs, self.task, self.full = jobs, None, False

    def update(self, progress: float | None = None, line: str | None = None, rows: list | None = None) -> None:
        if self["state"] != "running" or self.full:
            return
        if progress is not None:
            self["progress"] = min(max(float(progress), 0.0), 1.0)
        if line is not None:
            self["line"] = str(line)[:500]
        self["rows"].extend((rows or [])[:ROWS + 1 - len(self["rows"])])
        if len(self["rows"]) > ROWS:
            del self["rows"][ROWS:]
            self["line"], self.full = "More than 1,000", True
            self.task.cancel()
        self._jobs.changed(self)


def _message(job: dict) -> dict:
    return {"t": "job", "job": {key: value for key, value in job.items() if key != "rows"}}


class Jobs:
    def __init__(self, app):
        self.app = app
        self.all: dict[str, dict] = {}
        self.news = asyncio.Event()             # replaced at every change; who waits holds the one he saw
        self._changed: dict[str, dict] = {}

    def rows(self) -> list[dict]:
        """Newest first."""
        return sorted(self.all.values(), key=lambda job: job.get("started") or 0, reverse=True)

    def changed(self, job: dict) -> None:
        """Said at most four times a second. The rows come with the topic `jobs` only."""
        if not self._changed:
            asyncio.get_running_loop().call_later(0.25, self._say)
        self._changed[job["id"]] = job

    def _say(self) -> None:
        changed, self._changed = self._changed, {}
        for job in changed.values():
            self.app.broadcast(_message(job), key=("job", job["id"]), unlocked=True)
        self.news.set()
        self.news = asyncio.Event()

    def greet(self, session) -> None:
        """An app that was opened again finds what still runs."""
        for job in self.all.values():
            if job["state"] == "running":
                session.out.put(_message(job), key=("job", job["id"]))

    def from_root(self, job: dict) -> None:
        if isinstance(job.get("id"), str):
            known = self.all.get(job["id"], {})
            self.all[job["id"]] = dict(known) | job | {"root": True}
            self._forget_old()
            self.changed(self.all[job["id"]])

    def root_lost(self) -> None:
        self.all = {key: job for key, job in self.all.items() if not job["root"]}

    def _forget_old(self) -> None:
        over = [job for job in self.rows() if job.get("state") != "running"]
        for job in over[WHOLE:]:
            job["rows"] = []                    # the topic sends every row at every change
        for job in over[KEPT:]:
            del self.all[job["id"]]

    def start(self, kind: str, title: str, work: Callable) -> Job:
        if sum(1 for job in self.all.values() if job["state"] == "running" and not job["root"]) >= RUNNING:
            raise VpcError("busy", "Too many jobs run already.")
        job = Job(self, kind, title)
        self.all[job["id"]] = job
        job.task = self.app.spawn(self._run(job, work))
        self.changed(job)
        return job

    async def _run(self, job: Job, work: Callable) -> None:
        state = "done"
        try:
            await settled(work(job))
        except asyncio.CancelledError:
            state = "done" if job.full else "cancelled"
        except Exception as error:
            state, job["line"] = "failed", failure(error, self.app.pc, f"job {job['kind']}").msg
        job["state"] = state
        if state == "done":
            job["progress"] = 1.0
        self._forget_old()
        self.changed(job)

    def command(self, kind: str, title: str, argv: list[str], parse: Callable | None, env: dict | None) -> Job:
        async def work(job: Job) -> None:
            pipe = asyncio.subprocess.PIPE
            proc = await start(argv, env, stdin=asyncio.subprocess.DEVNULL, stdout=pipe,
                               stderr=asyncio.subprocess.STDOUT, limit=1 << 20)
            try:
                while line := await proc.stdout.readline():
                    text = line.decode("utf-8", "replace").rstrip("\r\n")
                    row = parse(text) if parse else None
                    job.update(rows=[row]) if row is not None else job.update(line=text)
                if await proc.wait():
                    raise VpcError("failed", job["line"] or f"It ended with {proc.returncode}.")
            finally:
                await end(proc)
        return self.start(kind, title, work)

    def cancel(self, job_id: str) -> None:
        job = self.all.get(job_id)
        if job is None or job["root"]:
            raise VpcError("not_found", "This job is not there any more.")
        if job["state"] == "running":
            job.task.cancel()

    async def close(self) -> None:
        tasks = [job.task for job in self.all.values() if isinstance(job, Job) and not job.task.done()]
        for task in tasks:
            task.cancel()
        if tasks:
            await asyncio.wait(tasks, timeout=5)
