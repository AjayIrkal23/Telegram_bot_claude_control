"""The door as a child of the agent (contracts 4). It ends with the pipe on its stdin, so it never outlives us."""
import asyncio
import json
import logging
import signal

log = logging.getLogger("vpc.agent")
LONGEST = 30                            # seconds between two starts
WELL = 60                               # after so long the next end counts as the first one


class Door:
    def __init__(self, config: dict, on_caa=lambda caa: None):
        self.argv = [config["door_bin"], "--config", config.get("path", ""), *config.get("door_args", [])]
        self.links, self.why = 0, ""                    # why: the front's reason, while it refuses this PC (27.2)
        self.on_caa, self.caa = on_caa, None            # whether the DNS names this PC, once it has looked
        self.proc: asyncio.subprocess.Process | None = None
        self._task: asyncio.Task | None = None
        self._known: list[str] = []

    def start(self) -> None:
        if self._task is None:
            self._task = asyncio.ensure_future(self._keep())

    async def stop(self) -> None:
        task, self._task = self._task, None
        if task:
            task.cancel()
            await asyncio.wait({task})

    @property
    def runs(self) -> bool:
        return self.proc is not None and self.proc.returncode is None

    def hang_up(self) -> None:
        """Every link and visitor anew: the network has changed under them."""
        if self.runs:
            self.proc.send_signal(signal.SIGHUP)

    def tell(self, known: list[str]) -> None:
        """The households that known.py keeps places for. The door sees no login, and forgets them when it ends."""
        self._known = known
        if self.runs:
            self.proc.stdin.write(json.dumps({"known": known}).encode() + b"\n")

    async def _keep(self) -> None:
        delay, clock = 1, asyncio.get_running_loop().time
        while True:
            began = clock()
            try:
                await self._run()
                log.error("the door ended with %s", self.proc.returncode)
            except OSError as error:
                log.error("the door does not start (%s)", error.strerror)
            except Exception:                   # it is the only way in: whatever it said, it is started again
                log.exception("the door had to be ended")
            if clock() - began > WELL:
                delay = 1
            await asyncio.sleep(delay)
            delay = min(delay * 2, LONGEST)

    async def _run(self) -> None:
        pipe = asyncio.subprocess.PIPE
        self.proc = proc = await asyncio.create_subprocess_exec(*self.argv, stdin=pipe, stdout=pipe)
        self.tell(self._known)
        try:
            while line := await proc.stdout.readline():
                try:
                    said = json.loads(line)
                    if isinstance(said.get("caa"), bool):
                        self.caa = said["caa"]
                        self.on_caa(self.caa)
                    else:
                        self.links = int(said["links"])
                        why = said.get("why")
                        self.why = why if not self.links and why in ("limit", "full", "blocked") else ""
                except (ValueError, KeyError, TypeError, AttributeError, OverflowError):
                    log.warning("the door said something else than its links")
            await proc.wait()
        finally:
            self.links, self.why = 0, ""
            proc.stdin.close()                  # the sign for it to end by itself
            try:
                await asyncio.wait_for(asyncio.shield(proc.wait()), 3)
            except (asyncio.TimeoutError, asyncio.CancelledError):
                proc.kill()
                await proc.wait()
