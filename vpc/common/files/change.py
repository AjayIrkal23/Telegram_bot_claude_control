"""files.write, mkdir and rename."""
import errno
import fcntl
import hashlib
import os
import stat
import time
from contextlib import contextmanager, suppress

from ..protocol import VpcError
from .browse import LIMIT
from .paths import absolute, errors, exchange, keep_name, like, named, new_name, noreplace, parent_of, part_name

TRADES = 8                  # so often a version that came in between is put back under the name


@contextmanager
def _beside(folder: int, name: str, data: bytes, mode: int):
    """The data under a hidden name; the block puts it in place. What is cut leaves no half file. Once the block
    has traded names, what lies under the hidden one may be somebody's text: it says so in `traded`."""
    part = part_name(name)
    fd = os.open(part, os.O_WRONLY | os.O_CREAT | os.O_EXCL | os.O_NOFOLLOW, mode, dir_fd=folder)
    traded: list = []
    try:
        view = memoryview(data)
        while view:
            view = view[os.write(fd, view):]
        yield fd, part, traded
    except BaseException:
        if not traded:
            with suppress(OSError):             # the first error is the one to tell
                os.unlink(part, dir_fd=folder)
        raise
    finally:
        os.close(fd)


def _one_at_a_time(folder: int) -> None:
    """Our own savers (the agent's, vpc-root's) take turns in a folder, until it is closed: between trading the
    names and looking, the name holds a text that is not confirmed yet, and none of us may build on it."""
    for _ in range(200):
        try:
            fcntl.flock(folder, fcntl.LOCK_EX | fcntl.LOCK_NB)
            return
        except BlockingIOError:
            time.sleep(0.01)            # held for long by somebody else: go on after 2 s without
        except OSError:
            return                      # a disk without locks


def _seen(folder: int, name: str, limit: int) -> tuple[int, str | None]:
    """Which file lies there and what it says; no text for what is no file to read. A link is never followed."""
    try:
        fd = os.open(name, os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK, dir_fd=folder)
    except OSError:
        return os.stat(name, dir_fd=folder, follow_symlinks=False).st_ino, None
    try:
        found = os.fstat(fd)
        if not stat.S_ISREG(found.st_mode) or found.st_size > limit:
            return found.st_ino, None
        return found.st_ino, hashlib.sha256(os.pread(fd, limit + 1, 0)).hexdigest()
    finally:
        os.close(fd)


def _take_the_name(folder: int, name: str, part: str, new: int, expected: str, ours: str, limit: int, traded: list):
    """`part` becomes `name`, but only if `name` still holds the expected text. The two trade their files in one
    step, then what came out is looked at. Whatever is neither that text nor our own is never removed."""
    changed = VpcError("busy", "It changed on the PC since you opened it.")
    mine = (os.fstat(new).st_ino, ours)
    try:
        exchange(folder, part, name)
    except FileNotFoundError:
        raise changed from None         # the file went away
    except OSError as error:
        if error.errno not in (errno.EINVAL, errno.ENOSYS):
            raise
        # a disk that cannot trade names (vfat, sshfs): one more look, right before the replace
        if _seen(folder, name, limit)[1] != expected:
            raise changed from None
        os.replace(part, name, src_dir_fd=folder, dst_dir_fd=folder)
        return
    traded.append(part)
    out = _seen(folder, part, limit)
    if out[1] == expected:
        os.unlink(part, dir_fd=folder)
        return
    # Somebody else wrote: their version goes back under the name. If yet another one was written meanwhile, it
    # comes out now, and being the newest it goes under the name instead; the older one stays beside it.
    under_the_name, going_back = mine, out
    for _ in range(TRADES):
        try:
            exchange(folder, part, name)
        except FileNotFoundError:           # the name was removed: put it back, over nothing
            with suppress(FileExistsError):
                noreplace(folder, part, folder, name)
            raise changed from None
        came_out = _seen(folder, part, limit)
        if came_out == under_the_name:      # nobody wrote in between
            break
        under_the_name, going_back = going_back, came_out
    if _seen(folder, part, limit)[1] in (expected, ours):
        os.unlink(part, dir_fd=folder)
    raise changed


def write(path: str, text: str, sha256: str, limit: int = LIMIT) -> dict:
    """Save a text file that was read whole, unless it changed since. sha256 "": a new file, never over one that
    is there. limit: the editor takes more than the Files tab (contracts 23.1)."""
    data = text.encode()
    most = f"{limit >> 20} MiB" if limit >= 1 << 20 else f"{limit >> 10} KiB"
    if len(data) > limit:
        raise VpcError("bad_args", f"Only files up to {most} are edited.")
    taken = VpcError("busy", "There is something of that name already.")
    with errors():
        if not sha256:
            if os.path.lexists(absolute(path)):         # also a link that leads nowhere
                raise taken
            with parent_of(path) as (folder, name), _beside(folder, new_name(name), data, 0o644) as (new, part, _):
                os.fsync(new)
                try:
                    noreplace(folder, part, folder, name)
                except FileExistsError:
                    raise taken from None
                keep_name(folder)
        else:
            with parent_of(os.path.realpath(absolute(path))) as (folder, name):
                _one_at_a_time(folder)
                old = os.open(name, os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK, dir_fd=folder)
                try:
                    found = os.fstat(old)
                    if not stat.S_ISREG(found.st_mode):
                        raise VpcError("refused", "That is not a normal file.")
                    if found.st_size > limit:
                        raise VpcError("refused", f"Only files up to {most} are edited.")
                    # a save by rename would get past it; root writes what it likes
                    if os.geteuid() and found.st_uid == os.geteuid() and not found.st_mode & stat.S_IWUSR:
                        raise VpcError("refused", "It is set to read only; change its permissions first.",
                                       {"reason": "permission"})
                    if hashlib.sha256(os.pread(old, limit + 1, 0)).hexdigest() != sha256:
                        raise VpcError("busy", "It changed on the PC since you opened it.")
                    with _beside(folder, name, data, 0o600) as (new, part, traded):
                        like(new, old, found, strict=True)
                        os.fsync(new)
                        ours = hashlib.sha256(data).hexdigest()
                        _take_the_name(folder, name, part, new, sha256, ours, limit, traded)
                        keep_name(folder)
                finally:
                    os.close(old)
    return {"size": len(data), "sha256": hashlib.sha256(data).hexdigest()}


def mkdir(path: str) -> dict:
    with errors(), parent_of(path) as (folder, name):
        os.mkdir(new_name(name), dir_fd=folder)
    return named("path", os.path.normpath(path))


def rename(path: str, name: str) -> dict:
    """Never overwrites."""
    new_name(name)
    with errors(), parent_of(path) as (folder, old):
        noreplace(folder, old, folder, name)
    return named("path", os.path.join(os.path.dirname(os.path.normpath(path)), name))
