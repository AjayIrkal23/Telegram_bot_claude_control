"""Four places for machines on this PC, and the memory and processors that stay free for colleagues
(test-machines.md 2). A place is a lock on a file, so it is free again however its holder ends."""
import asyncio
import fcntl
import json
import os
import sys
import time
from dataclasses import dataclass
from pathlib import Path

HOME = Path(os.environ.get("VPC_MACHINES") or Path.home() / ".cache/vpc-machines")
PLACES = 4
GB = 1 << 30
GROUP_START, PC_START, MORE = 8 * GB, 24 * GB, 4 * GB    # MORE: for each further machine taken in the same step
GROUP_STOP, PC_STOP = 3 * GB, 12 * GB
PRESSURE, PRESSURE_WAIT = 40.0, 600                       # `some avg60`; seconds that a busy PC can hold a start back
LOOK = 10                                                 # seconds between two looks


@dataclass(frozen=True)
class Figures:
    group: int          # bytes that the group of Claude's commands may still take
    pc: int             # bytes that the PC has available
    pressure: float     # `some avg60` of the processors


def group_free(folder: Path, root: Path = Path("/sys/fs/cgroup")) -> int | None:
    """The tightest limit on the way up: memory.max minus anon and shmem. The file cache does not count."""
    least = None
    while folder != root and root in folder.parents:
        try:
            limit = (folder / "memory.max").read_text().strip()
            if limit != "max":
                used = dict(line.split() for line in (folder / "memory.stat").read_text().splitlines())
                free = int(limit) - int(used["anon"]) - int(used["shmem"])
                least = free if least is None else min(least, free)
        except (OSError, KeyError, ValueError):
            pass
        folder = folder.parent
    return least


def read_figures(proc: Path = Path("/proc"), root: Path = Path("/sys/fs/cgroup")) -> Figures:
    memory = dict(line.split(":", 1) for line in (proc / "meminfo").read_text().splitlines())
    pc = int(memory["MemAvailable"].split()[0]) * 1024
    own = (proc / "self/cgroup").read_text().strip().split("::", 1)[-1]
    group = group_free(root / own.lstrip("/"), root)
    some = (proc / "pressure/cpu").read_text().split("\n", 1)[0]
    pressure = float(dict(word.split("=") for word in some.split()[1:])["avg60"])
    return Figures(pc if group is None else group, pc, pressure)


def short(f: Figures, machines: int = 1) -> str | None:
    """Why there is no memory for this many machines, or None."""
    more = MORE * (machines - 1)
    if f.group < GROUP_START + more:
        return f"the group of these commands has {f.group / GB:.1f} GB free of the {(GROUP_START + more) / GB:.0f} needed"
    if f.pc < PC_START + more:
        return f"the PC has {f.pc / GB:.1f} GB available of the {(PC_START + more) / GB:.0f} needed"
    return None


def starved(f: Figures) -> bool:
    return f.group < GROUP_STOP or f.pc < PC_STOP


class Place:
    def __init__(self, fd: int, path: Path, since: float):
        self.fd, self.path, self.since = fd, path, since

    def youngest(self) -> bool:
        """Whether no machine that runs now took its place after this one."""
        for other in self.path.parent.glob("place*"):
            if other == self.path:
                continue
            fd = os.open(other, os.O_RDWR)
            try:
                fcntl.flock(fd, fcntl.LOCK_EX | fcntl.LOCK_NB)
            except OSError:                              # held: a machine runs on it
                try:
                    if json.loads(os.pread(fd, 100, 0) or b"{}").get("since", 0) > self.since:
                        return False
                except ValueError:
                    pass
            finally:
                os.close(fd)
        return True

    def release(self) -> None:
        if self.fd >= 0:
            os.close(self.fd)
            self.fd = -1


class Places:
    def __init__(self, folder: Path = HOME / "slots", figures=read_figures, sleep=asyncio.sleep,
                 clock=time.monotonic, say=lambda text: print(text, file=sys.stderr, flush=True)):
        self.folder, self.figures, self.sleep, self.clock, self.say = folder, figures, sleep, clock, say

    def _grab(self, count: int) -> list[Place]:
        """`count` places in one step, or none."""
        self.folder.mkdir(parents=True, exist_ok=True)
        got: list[Place] = []
        for number in range(1, PLACES + 1):
            path = self.folder / f"place{number}"
            fd = os.open(path, os.O_RDWR | os.O_CREAT | os.O_CLOEXEC, 0o600)
            try:
                fcntl.flock(fd, fcntl.LOCK_EX | fcntl.LOCK_NB)
            except OSError:
                os.close(fd)
                continue
            since = time.time()
            os.ftruncate(fd, 0)
            os.pwrite(fd, json.dumps({"since": since, "pid": os.getpid()}).encode(), 0)
            got.append(Place(fd, path, since))
            if len(got) == count:
                return got
        for place in got:
            place.release()
        return []

    async def take(self, count: int = 1) -> list[Place]:
        """Waits for the places, the memory (as long as it takes) and quiet processors (at most 10 minutes)."""
        if not 1 <= count <= PLACES:
            raise ValueError(f"at most {PLACES} machines at once")
        busy_since, said = None, None
        while True:
            now = self.figures()
            why = short(now, count)
            if not why and now.pressure > PRESSURE:
                busy_since = self.clock() if busy_since is None else busy_since
                if self.clock() - busy_since < PRESSURE_WAIT:
                    why = f"the processors are busy (pressure {now.pressure:.0f})"
            if not why:
                got = self._grab(count)
                if got:
                    return got
                why = "the four places for machines are taken"
            if why.split()[0:3] != said:
                self.say(f"machines: waiting, {why}")
                said = why.split()[0:3]
            await self.sleep(LOOK)
