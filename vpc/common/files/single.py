"""One thing that is no folder, copied: it arrives under a hidden name and is renamed into place, so a cut copy leaves
the old one whole."""
import errno
import os
import stat
import time
from contextlib import suppress

from ..protocol import VpcError
from .paths import like, noreplace, part_name, shown

# Bytes between two flushes, more as long as one takes less than SOON seconds. A flush cannot be interrupted, and a
# cancelled job has 2 s (agent/env.py, end): with one flush of all at the end, minutes on a stick, it was killed in it
# and left the hidden file.
STEP, SOON = 16 << 20, 0.3


def clash(name: str) -> VpcError:
    return VpcError("refused", f"{shown(name)} is there already, and only one of the two is a folder.",
                    {"reason": "exists"})


def mark(found: os.stat_result) -> tuple[int, int, int]:
    """Another one as soon as somebody writes into the file or puts another in its place."""
    return found.st_ino, found.st_size, found.st_mtime_ns


def _data(source: int, target: int, size: int) -> None:
    """At most `size` bytes (a file that grows ends), holes kept."""
    position, loose, step = 0, 0, STEP
    while position < size:
        try:
            start = os.lseek(source, position, os.SEEK_DATA)
        except OSError as error:
            if error.errno == errno.ENXIO:
                break
            raise
        end = min(os.lseek(source, start, os.SEEK_HOLE), size)
        os.lseek(target, start, os.SEEK_SET)
        while start < end:
            sent = os.sendfile(target, source, start, min(end - start, step - loose))
            if not sent:
                break
            start += sent
            loose += sent
            if loose == step:
                began = time.monotonic()
                os.fdatasync(target)
                loose, step = 0, step * 2 if time.monotonic() - began < SOON else max(step // 2, STEP)
        position = end
    os.ftruncate(target, min(size, os.fstat(source).st_size))


def _put(folder: int, name: str, overwrite: bool, make) -> None:
    part = part_name(name, "vpc-copy")       # not "vpc-part": half a copy is nobody's text (browse.py)
    try:
        make(part)
        if overwrite:
            os.replace(part, name, src_dir_fd=folder, dst_dir_fd=folder)
        else:
            noreplace(folder, part, folder, name)
    except BaseException as error:
        with suppress(OSError):             # the first error is the one to tell
            os.unlink(part, dir_fd=folder)
        if isinstance(error, IsADirectoryError):
            raise clash(name) from None
        if isinstance(error, OSError) and error.filename == part:
            error.filename = name           # he knows his file, not our hidden one
        raise


def copy_one(src: int, name: str, found: os.stat_result, dst: int, overwrite: bool) -> tuple[int, int, int] | None:
    """The mark of what was copied; None for what cannot be copied, or not be made there."""
    if stat.S_ISLNK(found.st_mode):
        points = os.readlink(name, dir_fd=src)

        def link(part: str) -> None:
            os.symlink(points, part, dir_fd=dst)
            try:                    # as root: the link stays its owner's, like the files
                os.chown(part, found.st_uid, found.st_gid, dir_fd=dst, follow_symlinks=False)
            except PermissionError:
                pass

        try:
            _put(dst, name, overwrite, link)
        except PermissionError as error:
            if error.errno != errno.EPERM:      # that is a disk without links (FAT); else the folder is closed to us
                raise
            return None
        return mark(found)
    if stat.S_ISREG(found.st_mode):
        source = os.open(name, os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK, dir_fd=src)
        try:
            opened = os.fstat(source)

            def make(part: str) -> None:
                target = os.open(part, os.O_WRONLY | os.O_CREAT | os.O_EXCL | os.O_NOFOLLOW, 0o600, dir_fd=dst)
                try:
                    _data(source, target, opened.st_size)
                    like(target, source, opened)
                    os.utime(target, ns=(opened.st_atime_ns, opened.st_mtime_ns))
                    os.fsync(target)
                finally:
                    os.close(target)

            _put(dst, name, overwrite, make)
            return mark(opened)
        finally:
            os.close(source)
    return None                     # a pipe, socket or device
