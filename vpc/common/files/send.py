"""GET /dl/<token> (contracts 15): one file as it is, or a zip written straight into the answer."""
import os
import stat
import time
import zipfile

from ..protocol import VpcError
from .paths import errors, parent_of, shown
from .tree import tour

CHUNK = 1 << 20
UNSIZED = 16 << 20                          # the most that is read of a file that says no size
LONGEST = 65_000                            # bytes of a path that a zip can say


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
    """Exactly `size` bytes of one file, as the answer announced. `path` is resolved: a link there is a new one."""
    with errors():
        fd = os.open(path, os.O_RDONLY | os.O_NONBLOCK | os.O_NOFOLLOW)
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


def unsized(path: str) -> bytes:
    """What a file holds that says size 0: those of /proc and /sys have text all the same. b"" for an empty one."""
    with errors():
        fd = os.open(path, os.O_RDONLY | os.O_NONBLOCK | os.O_NOFOLLOW)
        try:
            if not stat.S_ISREG(os.fstat(fd).st_mode):
                raise VpcError("refused", "That is not a normal file.")
            data = bytearray()
            while len(data) <= UNSIZED and (more := os.read(fd, CHUNK)):
                data += more
        finally:
            os.close(fd)
    if len(data) > UNSIZED:
        raise VpcError("refused", "That file says no size and holds more than 16 MB.")
    return bytes(data)


def _info(name: str, found: os.stat_result) -> zipfile.ZipInfo:
    when = min(max(found.st_mtime, 315_600_000), 4_354_000_000)         # a zip knows the years 1980 to 2107
    info = zipfile.ZipInfo(name, time.localtime(when)[:6])
    info.external_attr = (found.st_mode & 0xFFFF) << 16
    info.compress_type = zipfile.ZIP_STORED if name.endswith("/") else zipfile.ZIP_DEFLATED
    info._compresslevel = 1
    return info


def _free(archive: zipfile.ZipFile, inside: str) -> str:
    """Two names that are no UTF-8 can read the same, and the second would be unpacked over the first."""
    stem, ending = os.path.splitext(inside)
    number = 1
    while inside in archive.NameToInfo:
        number += 1
        inside = f"{stem} ({number}){ending}"
    return inside


def _add(archive: zipfile.ZipFile, dir_fd: int, name: str, inside: str, left_out: list) -> None:
    try:
        fd = os.open(name, os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK, dir_fd=dir_fd)
    except OSError:
        left_out.append(inside)
        return
    try:
        found = os.fstat(fd)
        if stat.S_ISREG(found.st_mode):
            with archive.open(_info(_free(archive, inside), found), "w", force_zip64=True) as out:
                chunks = _chunks(fd, found.st_size)
                while True:
                    try:
                        chunk = next(chunks, None)
                    except OSError:             # a bad place on the disk must not cost all the others
                        left_out.append(f"{inside} (only its beginning)")
                        break
                    if chunk is None:
                        break
                    out.write(chunk)
    finally:
        os.close(fd)


def _add_item(archive: zipfile.ZipFile, parent: int, name: str, top: str, left_out: list) -> None:
    def cannot(path: str) -> None:
        left_out.append(top + shown(path[len(name):]))

    for folder, child, found, path, left in tour(parent, name, cannot=cannot):
        inside = top + shown(path[len(name):])
        if len(inside.encode()) > LONGEST:
            if not left:
                left_out.append(f"{inside[:200]}… (its path is too long for a zip)")
        elif stat.S_ISREG(found.st_mode):
            _add(archive, folder, child, inside, left_out)
        elif left:                                  # a folder that could be looked into gets its entry
            archive.writestr(_info(f"{inside}/", found), b"")


def zip_to(write, items: list[str]) -> None:
    """Links and special files are skipped. What cannot be read is named in the zip instead of cutting it."""
    left_out: list[str] = []
    used: set[str] = set()
    sink = _Sink(write)
    with errors(), zipfile.ZipFile(sink, "w") as archive:
        try:
            for item in items:
                with parent_of(item) as (parent, name):
                    # a chosen item that is gone fails the download
                    found = os.stat(name, dir_fd=parent, follow_symlinks=False)
                    top, number = shown(name), 1
                    stem, ending = (top, "") if stat.S_ISDIR(found.st_mode) else os.path.splitext(top)
                    while top in used:
                        number += 1
                        top = f"{stem} ({number}){ending}"
                    used.add(top)
                    _add_item(archive, parent, name, top, left_out)
            if left_out:
                note = "\n".join(["Could not be read:", *left_out, ""])
                archive.writestr(_free(archive, "NOT INCLUDED.txt"), note)
        except BaseException:
            sink.send = lambda data: None       # a cut download must not end like a whole one
            raise
