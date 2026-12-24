"""Copy and move. A file arrives under a hidden name and is renamed into place, so a cut copy leaves the old one
whole; every folder is opened without following links, so a swapped folder leads nowhere else."""
import errno
import os
import stat
from contextlib import closing

from ..protocol import VpcError
from .paths import DIR, absolute, like, noreplace, parent_of, part_name, shown
from .tree import Down, remove, tour, walk


def _data(source: int, target: int, size: int) -> None:
    """At most `size` bytes (a file that grows ends), holes kept."""
    position = 0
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
            sent = os.sendfile(target, source, start, end - start)
            if not sent:
                break
            start += sent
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
    except BaseException:
        try:
            os.unlink(part, dir_fd=folder)
        except FileNotFoundError:
            pass
        raise


def _one(src: int, name: str, found: os.stat_result, dst: int, overwrite: bool, skipped: list) -> None:
    """What is not a folder."""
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
        except PermissionError:     # a disk without links (FAT)
            skipped.append(name)
    elif stat.S_ISREG(found.st_mode):
        source = os.open(name, os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK, dir_fd=src)

        def make(part: str) -> None:
            opened = os.fstat(source)
            target = os.open(part, os.O_WRONLY | os.O_CREAT | os.O_EXCL | os.O_NOFOLLOW, 0o600, dir_fd=dst)
            try:
                _data(source, target, opened.st_size)
                like(target, source, opened)
                os.utime(target, ns=(opened.st_atime_ns, opened.st_mtime_ns))
                os.fsync(target)
            finally:
                os.close(target)

        try:
            _put(dst, name, overwrite, make)
        finally:
            os.close(source)
    else:
        skipped.append(name)        # a pipe, socket or device: not copied


def _copy(src: int, name: str, dst: int, overwrite: bool, dest: tuple, skipped: list) -> None:
    made: list[bool] = []                   # for each folder we are in: was it made here
    with closing(Down(dst)) as to:
        for folder, child, found, _, left in tour(src, name):
            if not stat.S_ISDIR(found.st_mode):
                _one(folder, child, found, to.fd, overwrite, skipped)
            elif not left:
                if (found.st_dev, found.st_ino) == dest:
                    raise VpcError("refused", "A folder cannot go into itself.")
                os.close(os.open(child, DIR, dir_fd=folder))    # what cannot be read leaves no empty folder
                try:
                    os.mkdir(child, 0o700, dir_fd=to.fd)
                    made.append(True)
                except FileExistsError:
                    if not overwrite:
                        raise
                    made.append(False)      # merged: only what has the same name is replaced
                to.into(child)
            else:
                if made.pop():              # after its content, which would change the time
                    source = os.open(child, DIR, dir_fd=folder)
                    try:
                        like(to.fd, source, found)
                        os.utime(to.fd, ns=(found.st_atime_ns, found.st_mtime_ns))
                    finally:
                        os.close(source)
                to.out()


def _moved(src: int, name: str, dst: int, overwrite: bool, dest: tuple) -> bool:
    """One thing to its new place. False: a folder met a folder, so what it holds is to be moved."""
    try:
        noreplace(src, name, dst, name)
    except FileExistsError:
        if not overwrite:
            raise
        there = os.stat(name, dir_fd=dst, follow_symlinks=False)
        if stat.S_ISDIR(there.st_mode) and stat.S_ISDIR(os.stat(name, dir_fd=src, follow_symlinks=False).st_mode):
            return False
        os.replace(name, name, src_dir_fd=src, dst_dir_fd=dst)  # a file over a folder, or the other way, raises
    except OSError as error:
        if error.errno != errno.EXDEV:
            raise
        skipped: list = []          # to another drive: the original goes only after all of it arrived
        _copy(src, name, dst, overwrite, dest, skipped)
        if skipped:
            raise VpcError("refused",
                           f"Not moved: {shown(skipped[0])} cannot be copied. The original is untouched.") from None
        walk(src, name, remove, os.fstat(src).st_dev)
    return True


def _move(src: int, name: str, dst: int, overwrite: bool, dest: tuple) -> None:
    """Renamed where that is possible; a folder that meets a folder is merged, child by child."""
    names, merging = iter([name]), []       # what is left to move here; (the folder, what is left above it)
    with closing(Down(src)) as here, closing(Down(dst)) as there:
        while True:
            child = next(names, None)
            if child is None:
                if not merging:
                    return
                child, names = merging.pop()
                there.out()
                here.out()
                os.rmdir(child, dir_fd=here.fd)
            elif not _moved(here.fd, child, there.fd, overwrite, dest):
                here.into(child)
                there.into(child)
                merging.append((child, names))
                names = iter(os.listdir(here.fd))


def run(items: list[str], dest: str, move: bool, overwrite: bool, say) -> None:
    """Everything is checked before anything changes."""
    real_dest = os.path.realpath(absolute(dest))
    target = os.open(real_dest, os.O_RDONLY | os.O_DIRECTORY)
    try:
        found = os.fstat(target)
        identity, names = (found.st_dev, found.st_ino), set()
        for item in items:
            with parent_of(item) as (folder, name):
                there = os.fstat(folder)
                if (there.st_dev, there.st_ino) == identity:
                    raise VpcError("refused", f"{shown(name)} is in that folder already.")
                os.stat(name, dir_fd=folder, follow_symlinks=False)
                source = os.path.join(os.path.realpath(os.path.dirname(os.path.normpath(item))), name)
                if real_dest == source or real_dest.startswith(source + "/"):
                    raise VpcError("refused", f"{shown(name)} cannot go into itself.")
                place = os.path.join(real_dest, name)
                if source.startswith(place + "/"):
                    raise VpcError("refused", f"{shown(name)} cannot replace the folder it lies in.")
                # `overwrite` is about what is in the folder already, never about one item of the choice over another
                if name in names or (not overwrite and os.path.lexists(place)):
                    raise VpcError("refused", f"{shown(name)} is there already.", {"reason": "exists"})
                names.add(name)
        for number, item in enumerate(items, 1):
            with parent_of(item) as (folder, name):
                say(f"{number} of {len(items)}: {name}")
                if move:
                    _move(folder, name, target, overwrite, identity)
                else:
                    skipped: list = []
                    _copy(folder, name, target, overwrite, identity, skipped)
                    for left in skipped:
                        say(f"Left out, it cannot be made there: {left}")
    finally:
        os.close(target)
