"""What vpc-root remembers of uploads as root. The list of transfers is the agent's (contracts 22.1), but it neither
hears of a file that was saved while the line broke, nor may it touch what lies on the disk as root:

- which files have come through: whoever did not hear it asks again, and must not find his own file in his way;
- which part files are left: when nobody has gone on with one for a day, it goes."""
import asyncio
import errno
import fcntl
import json
import os
import stat
import weakref

from vpc.common.protocol import VpcError

from ..store import Broken, read, write

DAY, SWEEP = 86400, 600
SOON = 5                                # seconds until it is written down: a folder of small files costs nothing
SAVED = 200
_all: weakref.WeakKeyDictionary = weakref.WeakKeyDictionary()       # core -> Notes


def mark(found: os.stat_result) -> tuple:
    """The same for as long as nobody else has written the file."""
    return found.st_dev, found.st_ino, found.st_size, found.st_mtime_ns


def same(path: str, seen: tuple) -> bool:
    try:
        return mark(os.lstat(path)) == seen
    except OSError:
        return False


class Notes:
    def __init__(self, core):
        self.clock, self.path = core.clock, core.store.path("uploads")
        self.saved: dict[tuple, tuple[str, tuple]] = {}         # which upload -> (path, its mark), until the next start
        self.proven: dict[tuple, str] = {}                      # which of those fitted their sum
        self.parts: dict[str, float] = _read(self.path)         # part file -> when something last came into it
        self._kept, self._keeping = dict(self.parts), None

    def came(self, core, part: str) -> None:
        self.parts[part] = self.clock.now()
        self._keep(core)

    def through(self, core, part: str, about: tuple, path: str, seen: tuple, sum: str | None = None) -> None:
        self.saved.pop(about, None)
        self.proven.pop(about, None)
        self.saved[about] = path, seen
        if sum:
            self.proven[about] = sum
        while len(self.saved) > SAVED:
            oldest = next(iter(self.saved))
            del self.saved[oldest]
            self.proven.pop(oldest, None)
        self.gone(core, part)

    def gone(self, core, part: str) -> None:
        self.parts.pop(part, None)
        self._keep(core)

    def _keep(self, core) -> None:
        if self._keeping is None or self._keeping.done():
            self._keeping = core.spawn(self._write())

    async def _write(self) -> None:
        while self.parts != self._kept:
            await asyncio.sleep(SOON)
            if (now := dict(self.parts)) != self._kept:
                await asyncio.to_thread(write, self.path, json.dumps({"parts": now}).encode())
                self._kept = now


def _read(path) -> dict[str, float]:
    try:
        found = (read(path) or {}).get("parts")
    except Broken:
        return {}
    return {part: at for part, at in found.items() if part.endswith(".vpc-part") and type(at) in (int, float)} \
        if isinstance(found, dict) else {}


def of(core) -> Notes:
    if core not in _all:
        _all[core] = Notes(core)
    return _all[core]


def _drop(part: str) -> bool:
    """Whether nothing of ours is there any more. One that is being written right now stays."""
    try:
        fd = os.open(part, os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK)
    except OSError as error:
        return error.errno in (errno.ENOENT, errno.ENOTDIR, errno.ELOOP)
    try:
        found = os.fstat(fd)
        if stat.S_ISREG(found.st_mode) and found.st_uid == os.geteuid() and found.st_nlink == 1:
            try:
                fcntl.flock(fd, fcntl.LOCK_EX | fcntl.LOCK_NB)
            except BlockingIOError:
                return False
            except OSError:             # a disk without locks, where the shared code uploads without one too
                pass
            os.unlink(part)
    except OSError:
        return False
    finally:
        os.close(fd)
    return True


async def throw(core, part: str) -> None:
    """The part of an upload that he stopped. Only one that an upload of ours has left."""
    notes = of(core)
    if part in notes.parts and await asyncio.to_thread(_drop, part):
        notes.gone(core, part)


async def sweep(core) -> None:
    notes = of(core)
    for part, at in list(notes.parts.items()):
        if core.clock.now() - at > DAY and await asyncio.to_thread(_drop, part) and notes.parts.get(part) == at:
            notes.gone(core, part)


async def _always(core) -> None:
    while True:
        try:
            await sweep(core)
        except (VpcError, OSError) as error:
            core.broke(error)
        await asyncio.sleep(SWEEP)


def setup(core) -> None:
    core.spawn(_always(core))
