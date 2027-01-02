"""What the children of one user tell each other through small files in his runtime folder: when one of them put
something in last, who still watches a monitor, and who has lent out which spare key."""
import fcntl
import mmap
import os
import re
import struct
import time


def _open(folder: str | None, name: str) -> int:
    os.makedirs(f"{folder}/vpc", mode=0o700, exist_ok=True)
    return os.open(f"{folder}/vpc/{name}", os.O_RDWR | os.O_CREAT | os.O_NOFOLLOW, 0o600)


class Stamp:
    """The time of the last input of all our children on this PC."""

    def __init__(self, folder: str | None):
        self._mine, self._shared = 0.0, None
        try:
            file = _open(folder, "screen-input")
            os.posix_fallocate(file, 0, 8)      # on a full disk here, not as a signal at the first write
            self._shared = mmap.mmap(file, 8)
            os.close(file)
        except OSError:                         # then only our own input is known
            pass

    def put(self) -> None:
        self._mine = time.monotonic()
        if self._shared:
            struct.pack_into("<d", self._shared, 0, self._mine)

    def ago(self) -> float:
        shared = struct.unpack_from("<d", self._shared, 0)[0] if self._shared else 0.0
        now = time.monotonic()
        return now - max([self._mine] + [shared] * (shared <= now))     # a time before the last restart does not count


class Watching:
    """Each child holds a shared lock while it shows its monitor; the kernel lets go of it when a child is killed."""

    def __init__(self, folder: str | None, monitor: str):
        self._file: int | None = None
        try:
            self._file = _open(folder, "screen-watched-" + re.sub(r"[^\w.-]", "_", monitor))
            fcntl.flock(self._file, fcntl.LOCK_SH)
        except OSError:                         # then this child knows of no other
            pass

    def last(self) -> bool:
        """Lets go; True when nobody else watches this monitor."""
        if self._file is None:
            return True
        try:
            fcntl.flock(self._file, fcntl.LOCK_EX | fcntl.LOCK_NB)
            return True
        except OSError:
            return False
        finally:
            os.close(self._file)
            self._file = None


class Claims:
    """The keys that a child has to itself: a lock on one byte for each. The kernel gives them back when it ends."""

    def __init__(self, folder: str | None):
        try:
            self._file = _open(folder, "screen-keys")       # never closed: that would give all of them back
        except OSError:                         # then this child knows of no other
            self._file = None

    def take(self, key: int) -> bool:
        """False when another child has it."""
        try:
            if self._file is not None:
                fcntl.lockf(self._file, fcntl.LOCK_EX | fcntl.LOCK_NB, 1, key)
            return True
        except OSError:
            return False

    def others(self, key: int) -> bool:
        """Whether another child has it."""
        if self._file is None:
            return False
        asked = struct.pack("hhqqi", fcntl.F_WRLCK, os.SEEK_SET, key, 1, 0)         # struct flock
        return struct.unpack("hhqqi", fcntl.fcntl(self._file, fcntl.F_GETLK, asked))[0] != fcntl.F_UNLCK
