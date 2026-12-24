"""The one way down a folder for whatever handles many files: by open folders, never through a link, on request
never onto another drive, and without recursion, with one descriptor however deep it goes."""
import os
import stat
from contextlib import closing

from ..protocol import VpcError
from .paths import DIR


def identity(fd: int) -> tuple[int, int]:
    found = os.fstat(fd)
    return found.st_dev, found.st_ino


class Down:
    """One open folder, somewhere below `top`: into a child and back out. close() leaves `top` open."""

    def __init__(self, top: int):
        self.top = self.fd = top
        self._above: list[tuple[int, int]] = []
        self._on_the_way: set[tuple[int, int]] = set()

    def into(self, name: str) -> None:
        here = identity(self.fd)
        self._on_the_way.add(here)
        inside = os.open(name, DIR, dir_fd=self.fd)         # a link swapped in just now is not followed
        try:
            if identity(inside) in self._on_the_way:        # a bind mount: it would go on for ever
                raise VpcError("refused", "A folder is mounted inside itself; unmount it first.")
        except BaseException:
            os.close(inside)
            raise
        self._above.append(here)
        self.close()
        self.fd = inside

    def out(self) -> None:
        """To the folder above, checked to be the one that was left: somebody may have moved this one meanwhile."""
        above = self._above.pop()
        parent = os.open("..", DIR, dir_fd=self.fd) if self._above else self.top
        if parent != self.top and identity(parent) != above:
            os.close(parent)
            raise VpcError("busy", "A folder was moved meanwhile.")
        self._on_the_way.discard(above)
        self.close()
        self.fd = parent

    def close(self) -> None:
        if self.fd != self.top:
            os.close(self.fd)


def tour(dir_fd: int, name: str, device: int | None = None, cannot=None):
    """(folder fd, name, stat, path from `name` down, left) for `name` and all below it. A folder comes twice:
    before anything of it is looked at, and with `left` after all of it. The fd holds until the next step.
    device: the drive not to leave. cannot(path): told what could not be looked into, which else raises."""
    frames: list = []                       # (name, stat, the names left above it) of the folders we are in
    names, prefix = iter([name]), ""
    with closing(Down(dir_fd)) as at:
        while True:
            child = next(names, None)
            if child is None:
                if not frames:
                    return
                child, found, names = frames.pop()
                at.out()
                path, prefix = prefix[:-1], prefix[:-(len(child) + 1)]
                yield at.fd, child, found, path, True
                continue
            path = prefix + child
            try:
                found = os.stat(child, dir_fd=at.fd, follow_symlinks=False)
                yield at.fd, child, found, path, False
                if not stat.S_ISDIR(found.st_mode):
                    continue
                if device is not None and found.st_dev != device:
                    raise VpcError("refused", "A drive is mounted inside; unmount it first.")
                at.into(child)
                try:
                    inside = iter(os.listdir(at.fd))
                except OSError:
                    at.out()
                    raise
            except OSError:
                if not cannot:
                    raise
                cannot(path)
                continue
            frames.append((child, found, names))
            names, prefix = inside, f"{path}/"


def walk(dir_fd: int, name: str, visit, device: int, first: bool = False) -> int:
    """visit(dir_fd, name, stat) for `name` and everything below it, on the drive `device`: what a folder holds
    before the folder itself, with `first` the folder before. Returns how many."""
    count = 0
    for folder, child, found, _, left in tour(dir_fd, name, device):
        if not stat.S_ISDIR(found.st_mode) or left != first:
            visit(folder, child, found)
            count += 1
    return count


def remove(dir_fd: int, name: str, found: os.stat_result) -> None:
    """A visit of walk(): unlink what it is."""
    if stat.S_ISDIR(found.st_mode):
        os.rmdir(name, dir_fd=dir_fd)
    else:
        os.unlink(name, dir_fd=dir_fd)
