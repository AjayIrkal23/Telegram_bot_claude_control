"""Opens a text for the editor and saves it (contracts 23.1). How a file is replaced stands in vpc/common/files."""
import hashlib
import os
import stat
import time

from ...common import files
from ...common.files.paths import absolute, errors, named
from ...common.protocol import VpcError
from ..outbox import MESSAGE, dump
from .project import project
from .secret import is_secret

LIMIT = 2 * 1024 * 1024
ROOM = MESSAGE - 64 * 1024              # for the text in a message to the page; JSON writes some letters with six


def large(size: int) -> VpcError:
    return VpcError("refused", "The editor takes up to 2 MB.", {"reason": "large", "size": size})


def decode(data: bytes) -> str:
    try:
        text = data.decode()
    except UnicodeDecodeError:
        text = "\0"
    if "\0" in text:
        raise VpcError("refused", "That is not text.", {"reason": "binary"})
    return text


def _normal(found: os.stat_result) -> None:
    if not stat.S_ISREG(found.st_mode):
        raise VpcError("refused", "That is not a normal file.", {"reason": "binary"})


def read(path: str) -> tuple[bytes, os.stat_result]:
    """The whole file, a link followed. A pipe or a device is not even opened: who waits at its other end would be woken up."""
    with errors():
        _normal(os.stat(path))
        fd = os.open(path, os.O_RDONLY | os.O_NONBLOCK | os.O_CLOEXEC)
        try:
            found = os.fstat(fd)
            _normal(found)              # it may be another one by now
            if found.st_size > LIMIT:
                raise large(found.st_size)
            data = b""
            while len(data) <= LIMIT and (more := os.read(fd, LIMIT + 1 - len(data))):
                data += more
        finally:
            os.close(fd)
    if len(data) > LIMIT:               # it grew, or it is one of those that say 0
        raise large(len(data))
    return data, found


def _can_write(path: str, found: os.stat_result) -> bool:
    """As files.write needs it: a file of his own, in a folder that takes another one beside it."""
    real = os.path.realpath(path)
    return (found.st_uid == os.geteuid() and os.access(real, os.W_OK)
            and os.access(os.path.dirname(real), os.W_OK | os.X_OK))


def open_text(path: str, roots: list[str]) -> dict:
    path = os.path.normpath(absolute(path))
    with errors():
        is_dir = stat.S_ISDIR(os.stat(path).st_mode)
    if is_dir:
        return {**named("path", path), "dir": True, "project": project(path, roots)}
    data, found = read(path)
    text = decode(data)
    if len(dump(text)) > ROOM:
        raise large(len(data))
    return {**named("path", path), "dir": False, "text": text, "size": len(data), "mtime": int(found.st_mtime),
            "sha256": hashlib.sha256(data).hexdigest(), "can_write": _can_write(path, found),
            "secret": is_secret(path, text), "project": project(path, roots)}


def save(path: str, text: str, sha256: str) -> dict:
    done = files.write(path, text, sha256, limit=LIMIT)
    try:
        mtime = int(os.stat(path).st_mtime)
    except OSError:                     # it is saved; that it is gone again the page hears from the topic
        mtime = int(time.time())
    return {"size": done["size"], "mtime": mtime, "sha256": done["sha256"], "secret": is_secret(path, text)}
