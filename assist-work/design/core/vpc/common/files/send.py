"""GET /dl/<token> (contracts 15): one file as it is, or a zip written straight into the answer."""
import os
import stat
import time
import zipfile

from ..protocol import VpcError
from .paths import errors, parent_of, shown

CHUNK = 1 << 20


class _Sink:
    """zipfile writes into it; without tell() and seek() it streams."""

    def __init__(self, write):
        self.send = write

    def write(self, data) -> int:
        self.send(bytes(data))
        return len(data)

    def flush(self) -> None:
        pass


def _chunks(fd: int, size: int):
    """At most `size` bytes: a file that grows while it is sent does not go on for ever."""
    while size and (chunk := os.read(fd, min(CHUNK, size))):
        size -= len(chunk)
        yield chunk


def file_to(write, path: str, size: int) -> None:
    """Exactly `size` bytes of one file, as the answer announced."""
    with errors():
        fd = os.open(path, os.O_RDONLY | os.O_NONBLOCK)
        try:
            if not stat.S_ISREG(os.fstat(fd).st_mode):
                raise VpcError("refused", "That is not a normal file.")
            for chunk in _chunks(fd, size):
                write(chunk)
                size -= len(chunk)
        finally:
            os.close(fd)
    if size:
        raise VpcError("failed", "The file got shorter while it was sent.")


def _info(name: str, found: os.stat_result) -> zipfile.ZipInfo:
    when = time.localtime(max(found.st_mtime, 315_600_000))[:6]        # a zip starts in 1980
    info = zipfile.ZipInfo(name, when if when[0] < 2108 else (2107, 12, 31, 0, 0, 0))
    info.external_attr = (found.st_mode & 0xFFFF) << 16
    info.compress_type = zipfile.ZIP_STORED if name.endswith("/") else zipfile.ZIP_DEFLATED
    info._compresslevel = 1
    return info


def _add(archive: zipfile.ZipFile, dir_fd: int, name: str, inside: str, left_out: list) -> None:
    try:
        fd = os.open(name, os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK, dir_fd=dir_fd)
    except OSError:
        left_out.append(inside)
        return
    try:
        found = os.fstat(fd)
        if stat.S_ISREG(found.st_mode):
            with archive.open(_info(inside, found), "w", force_zip64=True) as out:
                for chunk in _chunks(fd, found.st_size):
                    out.write(chunk)
    finally:
        os.close(fd)


def _add_item(archive: zipfile.ZipFile, parent: int, name: str, top: str, left_out: list) -> None:
    found = os.stat(name, dir_fd=parent, follow_symlinks=False)
    if stat.S_ISREG(found.st_mode):
        _add(archive, parent, name, top, left_out)
    if not stat.S_ISDIR(found.st_mode):
        return

    def cannot(error: OSError) -> None:
        left_out.append(shown(str(error.filename)))

    for folder, _, names, fd in os.fwalk(name, dir_fd=parent, onerror=cannot):
        inside = top + shown(folder[len(name):])
        archive.writestr(_info(f"{inside}/", os.fstat(fd)), b"")
        for child in names:
            try:
                here = os.stat(child, dir_fd=fd, follow_symlinks=False)
            except FileNotFoundError:
                left_out.append(f"{inside}/{shown(child)}")
                continue
            if stat.S_ISREG(here.st_mode):
                _add(archive, fd, child, f"{inside}/{shown(child)}", left_out)


def zip_to(write, items: list[str]) -> None:
    """Links and special files are skipped. What cannot be read is named in the zip instead of cutting it."""
    left_out: list[str] = []
    used: set[str] = set()
    sink = _Sink(write)
    with errors(), zipfile.ZipFile(sink, "w") as archive:
        try:
            for item in items:
                with parent_of(item) as (parent, name):
                    top, number = shown(name), 1
                    while top in used:
                        number += 1
                        top = f"{shown(name)} ({number})"
                    used.add(top)
                    _add_item(archive, parent, name, top, left_out)
            if left_out:
                archive.writestr("NOT INCLUDED.txt", "Could not be read:\n" + "\n".join(left_out) + "\n")
        except BaseException:
            sink.send = lambda data: None       # a cut download must not end like a whole one
            raise
