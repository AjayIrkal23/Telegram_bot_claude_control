"""The one way down a folder for whatever changes many files: by open folders, never through a link, never onto
another drive."""
import os
import stat

from ..protocol import VpcError
from .paths import DIR


def walk(dir_fd: int, name: str, visit, device: int, first: bool = False) -> int:
    """visit(dir_fd, name, stat) for `name` and everything below it, what a folder holds before the folder itself
    (`first`: the folder before). `device` is the drive of the folder we started in. Returns how many it visited."""
    # shortcut: one Python frame per level, so about 900 folders deep (as transfer._copy); a stack if that is hit
    found = os.stat(name, dir_fd=dir_fd, follow_symlinks=False)
    count = 1
    if first:
        visit(dir_fd, name, found)
    if stat.S_ISDIR(found.st_mode):
        if found.st_dev != device:
            raise VpcError("refused", "A drive is mounted inside; unmount it first.")
        fd = os.open(name, DIR, dir_fd=dir_fd)     # a link swapped in just now is not followed
        try:
            for child in os.listdir(fd):
                count += walk(fd, child, visit, device, first)
        finally:
            os.close(fd)
    if not first:
        visit(dir_fd, name, found)
    return count


def remove(dir_fd: int, name: str, found: os.stat_result) -> None:
    """A visit of walk(): unlink what it is."""
    if stat.S_ISDIR(found.st_mode):
        os.rmdir(name, dir_fd=dir_fd)
    else:
        os.unlink(name, dir_fd=dir_fd)
