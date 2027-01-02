"""files.delete, files.chmod and rfiles.chown: several items at once, and all that lies in them."""
import grp
import os
import pwd
import re
import stat
import unicodedata

from ..protocol import VpcError
from .paths import absolute, errors, parent_of, shown
from .tree import mount_points, refuse_mounts, remove, walk


def _typed(items: list[str], typed: str | None) -> None:
    """Where a folder is among them, its name (that of the first one) has to be typed."""
    for item in items:
        path = os.path.normpath(absolute(item))
        if path.rstrip("/") and os.path.isdir(path) and not os.path.islink(path):
            name = shown(os.path.basename(path))
            # a folder from a Mac has its é in two pieces, which no keyboard types
            if unicodedata.normalize("NFC", typed or "") != unicodedata.normalize("NFC", name):
                raise VpcError("refused", f"Type {name} to confirm.", {"reason": "typed", "name": name})
            return


def _each(items: list[str], visit, recursive: bool, first: bool = False, goes: bool = False) -> dict:
    """goes: they are deleted, so one that is gone already is passed over, unless all are, and a drive itself stays;
    else what is mounted at the item may be meant."""
    done, gone = 0, None
    with errors():
        points = mount_points() if recursive else []
    for check in (True, False) if recursive else (False,):          # all are looked at before the first one changes
        for item in items:
            try:
                with errors(), parent_of(item) as (folder, name):
                    if check:
                        refuse_mounts(points, folder, name, itself=goes)
                    elif recursive:
                        at = os.fstat(folder) if goes else os.stat(name, dir_fd=folder, follow_symlinks=False)
                        done += walk(folder, name, visit, at.st_dev, first)
                    else:
                        visit(folder, name, os.stat(name, dir_fd=folder, follow_symlinks=False))
                        done += 1
            except VpcError as error:
                if not goes or error.extra.get("reason") != "gone":
                    raise
                gone = error
    if gone and not done:
        raise gone
    return {"done": done}


def delete(items: list[str], typed: str | None = None) -> dict:
    _typed(items, typed)
    return _each(items, remove, recursive=True, goes=True)


def chmod(items: list[str], mode: str, recursive: bool = False, typed: str | None = None) -> dict:
    if not re.fullmatch(r"[0-7]{3,4}", mode):
        raise VpcError("bad_args", "A mode is three or four digits from 0 to 7.")
    bits = int(mode, 8)
    if recursive:
        _typed(items, typed)

    def visit(folder: int, name: str, found: os.stat_result) -> None:
        if stat.S_ISLNK(found.st_mode):
            return                          # never follows a link
        fd = os.open(name, os.O_PATH | os.O_NOFOLLOW, dir_fd=folder)
        try:
            if not stat.S_ISLNK(os.fstat(fd).st_mode):
                os.chmod(f"/proc/self/fd/{fd}", bits)
        finally:
            os.close(fd)

    # a mode that lets the owner in is set on the way down, so that a locked folder opens; else on the way up
    return _each(items, visit, recursive, first=bits & 0o500 == 0o500)


def chown(items: list[str], owner: str, group: str, recursive: bool = False, typed: str | None = None) -> dict:
    try:
        uid = int(owner) if owner.isdigit() else pwd.getpwnam(owner).pw_uid
        gid = int(group) if group.isdigit() else grp.getgrnam(group).gr_gid
        if max(uid, gid) >= 2**32 - 1:          # the last one is -1 to the kernel, "leave it as it is"
            raise ValueError
    except (KeyError, ValueError):
        raise VpcError("bad_args", "There is no such user or group.") from None
    if recursive:
        _typed(items, typed)

    def visit(folder: int, name: str, found: os.stat_result) -> None:
        os.chown(name, uid, gid, dir_fd=folder, follow_symlinks=False)         # a link itself, never its target

    return _each(items, visit, recursive)
