"""files.list, files.stat, files.read."""
import base64
import codecs
import grp
import hashlib
import mimetypes
import os
import pwd
import re
import stat as st_mode
import time
from functools import lru_cache

from ..protocol import VpcError, b64u
from .paths import absolute, errors, kind, named, shown

PAGE = 200
LIMIT = 262144
# what a save leaves beside a file when somebody else wrote at the same moment, or when it was cut (change.py)
_KEPT = re.compile(r"\.(.+)\.[0-9a-f]{8}\.vpc-part", re.S)


@lru_cache(256)
def _owner(uid: int) -> str:
    try:
        return pwd.getpwuid(uid).pw_name
    except KeyError:
        return str(uid)


@lru_cache(256)
def _group(gid: int) -> str:
    try:
        return grp.getgrgid(gid).gr_name
    except KeyError:
        return str(gid)


def _facts(found: os.stat_result) -> dict:
    return {"type": kind(found.st_mode), "size": found.st_size, "mtime": int(found.st_mtime),
            "mode": f"{st_mode.S_IMODE(found.st_mode):04o}", "owner": _owner(found.st_uid)}


def _title(when: float) -> str:
    then = time.localtime(when)
    day = "" if time.strftime("%F", then) == time.strftime("%F") else f"{then.tm_mday} {time.strftime('%b', then)} "
    return f"Your text of {day}{time.strftime('%H:%M', then)}"


def list_dir(path: str, hidden: bool = False, sort: str = "name", desc: bool = False, page: int = 0) -> dict:
    path = os.path.normpath(absolute(path))
    rows = []
    with errors(), os.scandir(path) as entries:
        for entry in entries:
            # a kept text is listed also without the hidden files, else nobody would ever find it
            if hidden or not entry.name.startswith(".") or _KEPT.fullmatch(entry.name):
                try:
                    rows.append((entry.name, entry.stat(follow_symlinks=False)))
                except FileNotFoundError:
                    pass                    # gone while we looked
    key = {"name": lambda r: (r[0].casefold(), r[0]), "size": lambda r: r[1].st_size,
           "mtime": lambda r: r[1].st_mtime}[sort]
    rows.sort(key=key, reverse=desc)
    rows.sort(key=lambda r: not st_mode.S_ISDIR(r[1].st_mode))      # folders first, either way round
    out = []
    for name, found in rows[page * PAGE:(page + 1) * PAGE]:
        entry = {"name": shown(name), **_facts(found)}
        if entry["name"] != name:
            entry["b"] = b64u(os.fsencode(name))
        if st_mode.S_ISLNK(found.st_mode):
            try:
                entry["target"] = shown(os.readlink(os.path.join(path, name)))
            except OSError:
                pass
        if (kept := _KEPT.fullmatch(name)) and st_mode.S_ISREG(found.st_mode):
            entry["kept"] = {"of": shown(kept[1]), "title": _title(found.st_mtime)}
        out.append(entry)
    parent = {"parent": None} if path == "/" else named("parent", os.path.dirname(path))
    return {**named("path", path), **parent, "entries": out, "total": len(rows), "page_size": PAGE}


def stat(path: str) -> dict:
    path = os.path.normpath(absolute(path))
    with errors():
        found = os.lstat(path)
        out = {**named("path", path), "name": shown(os.path.basename(path)), **_facts(found),
               "group": _group(found.st_gid),
               "mime": "inode/directory" if st_mode.S_ISDIR(found.st_mode)
               else mimetypes.guess_type(shown(path))[0] or "application/octet-stream",
               "can_read": os.access(path, os.R_OK), "can_write": os.access(path, os.W_OK)}
        if st_mode.S_ISLNK(found.st_mode):
            out["target"] = shown(os.readlink(path))
    return out


def _text(data: bytes, from_start: bool, to_end: bool) -> str | None:
    """None for what is not text. A piece may start and end inside a character."""
    if b"\0" in data:
        return None
    start = 0
    while not from_start and start < min(3, len(data)) and data[start] & 0xC0 == 0x80:
        start += 1
    try:
        return codecs.getincrementaldecoder("utf-8")().decode(data[start:], final=to_end)
    except UnicodeDecodeError:
        return None


def read(path: str, offset: int = 0, limit: int = LIMIT, tail: bool = False) -> dict:
    absolute(path)
    with errors():
        fd = os.open(path, os.O_RDONLY | os.O_NONBLOCK | os.O_CLOEXEC)
        try:
            found = os.fstat(fd)
            if not st_mode.S_ISREG(found.st_mode):
                raise VpcError("refused", "That is not a normal file.")
            limit = max(1, min(limit, LIMIT))
            offset = max(0, found.st_size - limit) if tail else max(0, offset)
            data = os.pread(fd, limit, offset)
            to_end = not os.pread(fd, 1, offset + len(data))
        finally:
            os.close(fd)
    text = _text(data, offset == 0, to_end)
    out = {"size": found.st_size or len(data), "binary": text is None}        # files of /proc say 0
    out.update({"b64": base64.b64encode(data).decode()} if text is None else {"text": text})
    if offset == 0 and to_end:
        out["sha256"] = hashlib.sha256(data).hexdigest()
    return out
