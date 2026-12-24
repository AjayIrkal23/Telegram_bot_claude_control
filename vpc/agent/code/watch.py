"""The files that are open in the editor (topic `code_files`): which version of each lies on the disk now."""
import hashlib
import os
import stat
import time

from ...common.files.paths import absolute
from ...common.protocol import VpcError
from .text import LIMIT

MOST = 12
KEPT = 200
FRESH = 2 * 10**9                       # ns: so long after a change the clock of the disk may not tell a second one apart
_known: dict[str, tuple[tuple, str]] = {}


def _mark(found: os.stat_result) -> tuple:
    return found.st_dev, found.st_ino, found.st_size, found.st_mtime_ns, found.st_ctime_ns


def _sha(path: str, found: os.stat_result) -> str:
    """Read only when something about the file is different from the last look."""
    mark = _mark(found)
    known = _known.get(path)
    if known and known[0] == mark:
        return known[1]
    fd = os.open(path, os.O_RDONLY | os.O_NONBLOCK | os.O_CLOEXEC)
    with open(fd, "rb") as file:
        sha = hashlib.sha256(file.read(LIMIT + 1)).hexdigest()
        same = _mark(os.fstat(fd)) == mark
    if same and time.time_ns() - max(found.st_mtime_ns, found.st_ctime_ns) > FRESH:
        if len(_known) >= KEPT:
            _known.clear()
        _known[path] = mark, sha
    return sha


def _row(path: str) -> dict:
    try:
        found = os.stat(path)
        if not stat.S_ISREG(found.st_mode):
            return {"path": path, "gone": True}
        # Too large for the editor by now: no text has the empty sum, so the page opens it again and hears why.
        sha = _sha(path, found) if found.st_size <= LIMIT else ""
    except (FileNotFoundError, NotADirectoryError):
        return {"path": path, "gone": True}
    except OSError:                     # no right to read it any more
        return {"path": path, "sha256": "", "size": 0, "mtime": 0}
    return {"path": path, "sha256": sha, "size": found.st_size, "mtime": int(found.st_mtime)}


def rows(paths: object) -> dict:
    if not isinstance(paths, list) or len(paths) > MOST or not all(isinstance(path, str) for path in paths):
        raise VpcError("bad_args", f"paths: at most {MOST} files")
    return {"rows": [_row(absolute(path)) for path in paths]}
