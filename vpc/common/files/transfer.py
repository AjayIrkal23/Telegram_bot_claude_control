"""Copy and move of whole folders. Every folder is opened without following links, so a swapped folder leads nowhere
else; what is no folder is copied in single.py."""
import errno
import os
import stat
from contextlib import closing

from ..protocol import VpcError
from .paths import DIR, absolute, like, noreplace, parent_of, shown, sync_disk
from .single import clash, copy_one, mark
from .tree import Down, mount_points, refuse_mounts, remove, tour, walk


def _folder(path: str, dir_fd: int | None = None) -> bool:
    """A folder itself, not a link to one."""
    return stat.S_ISDIR(os.stat(path, dir_fd=dir_fd, follow_symlinks=False).st_mode)


def _copy(src: int, name: str, dst: int, overwrite: bool, dest: tuple, arrived: set | None = None) -> list[str]:
    """The names of what was left out. arrived: gets the marks of what was copied."""
    made: list[bool] = []                   # for each folder we are in: was it made here
    skipped: list[str] = []
    with closing(Down(dst)) as to:
        for folder, child, found, _, left in tour(src, name):
            if not stat.S_ISDIR(found.st_mode):
                done = copy_one(folder, child, found, to.fd, overwrite)
                if not done:
                    skipped.append(child)
                elif arrived is not None:
                    arrived.add(done)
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
                    if not _folder(child, to.fd):
                        raise clash(child) from None
                    made.append(False)      # merged: only what has the same name is replaced
                to.into(child)
            else:
                full = os.dup(to.fd)
                try:
                    to.out()                    # first: a mode without x would leave no way back out
                    if made.pop():              # after its content, which would change the time
                        source = os.open(child, DIR, dir_fd=folder)
                        try:
                            like(full, source, found)
                            os.utime(full, ns=(found.st_atime_ns, found.st_mtime_ns))
                        finally:
                            os.close(source)
                finally:
                    os.close(full)
    return skipped


def _clear(src: int, name: str, device: int, arrived: set) -> None:
    """The original goes after its copy, but nothing that was written since: the copy does not have that. All of it is
    looked at before the first file goes, and each one again right before."""
    def look(folder: int, child: str, found: os.stat_result,
             said: str = "Not moved: {} was written while it was copied. The original is untouched.") -> None:
        if not stat.S_ISDIR(found.st_mode) and mark(found) not in arrived:
            raise VpcError("busy", said.format(shown(child)))

    def go(folder: int, child: str, found: os.stat_result) -> None:
        look(folder, child, found, "{} was written while it was moved. It is still in the old place.")
        remove(folder, child, found, "moved")

    walk(src, name, look, device)
    walk(src, name, go, device)


def _moved(src: int, name: str, dst: int, overwrite: bool, dest: tuple) -> bool:
    """One thing to its new place. False: a folder met a folder, so what it holds is to be moved."""
    try:
        noreplace(src, name, dst, name)
    except FileExistsError:
        if not overwrite:
            raise
        here, there = (os.stat(name, dir_fd=fd, follow_symlinks=False) for fd in (src, dst))
        if stat.S_ISDIR(here.st_mode) != stat.S_ISDIR(there.st_mode):
            raise clash(name) from None
        if stat.S_ISDIR(here.st_mode):
            return False
        if os.path.samestat(here, there):       # two names of one file: a rename would leave both and call it done
            os.unlink(name, dir_fd=src)
        else:
            os.replace(name, name, src_dir_fd=src, dst_dir_fd=dst)
    except OSError as error:
        if error.errno != errno.EXDEV:
            raise
        device = os.fstat(src).st_dev
        refuse_mounts(mount_points(), src, name)
        for _ in tour(src, name, device):       # a drive mounted inside ends it before anything is copied
            pass
        arrived: set = set()        # to another drive: the original goes only after all of it arrived
        if skipped := _copy(src, name, dst, overwrite, dest, arrived):
            raise VpcError("refused",
                           f"Not moved: {shown(skipped[0])} cannot be copied. The original is untouched.") from None
        sync_disk(dst)              # arrived: on the other drive, not only in memory (a stick may be pulled next)
        _clear(src, name, device, arrived)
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
                remove(here.fd, child, os.stat(child, dir_fd=here.fd, follow_symlinks=False), "moved")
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
                if os.path.lexists(place) and _folder(place) != _folder(name, folder):
                    raise clash(name)
                names.add(name)
        for number, item in enumerate(items, 1):
            with parent_of(item) as (folder, name):
                say(f"{number} of {len(items)}: {name}")
                if move:
                    _move(folder, name, target, overwrite, identity)
                else:
                    for left in _copy(folder, name, target, overwrite, identity):
                        say(f"Left out, it cannot be made there: {left}")
    finally:
        os.close(target)
