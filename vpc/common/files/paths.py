"""Paths, names and errors, the same for every file operation."""
import ctypes
import errno
import os
import stat
import unicodedata
from contextlib import contextmanager, suppress

from ..protocol import VpcError, b64u

DIR = os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW | os.O_CLOEXEC
_libc = ctypes.CDLL(None, use_errno=True)
_GONE = ("not_found", "It is not there any more.", "gone")
_PERMISSION = ("refused", "No permission.", "permission")
_EXISTS = ("refused", "There is already something with that name.", "exists")
_FULL = ("failed", "The disk is full.", "full")
_ERRORS = {errno.ENOENT: _GONE, errno.ENOTDIR: ("not_found", "That is not a folder.", "gone"),
           errno.EACCES: _PERMISSION, errno.EPERM: _PERMISSION,
           errno.EROFS: ("refused", "That disk is read only.", "permission"),
           errno.EEXIST: _EXISTS, errno.ENOTEMPTY: _EXISTS, errno.EISDIR: _EXISTS,
           errno.ENOSPC: _FULL, errno.EDQUOT: _FULL,
           errno.EFBIG: ("failed", "The file is too large for that disk.", ""),         # FAT and more than 4 GB
           errno.ELOOP: ("refused", "That is a link.", "link"),
           errno.ENAMETOOLONG: ("bad_args", "The name is too long.", "name")}


def explain(error: OSError) -> VpcError:
    if error.errno == errno.EINVAL and isinstance(error.filename, str):     # FAT and exFAT, for a name with : ? * < > |
        return VpcError("failed", "That drive does not take such a name.", {"reason": "name"})
    code, message, reason = _ERRORS.get(error.errno, ("failed", error.strerror or "It did not work.", ""))
    return VpcError(code, message, {"reason": reason} if reason else {})


@contextmanager
def errors():
    try:
        yield
    except OSError as error:
        raise explain(error) from error


def absolute(path: str) -> str:
    """The registry checks this too; vpc-root must not depend on that."""
    if not isinstance(path, str) or not path.startswith("/") or "\0" in path or ".." in path.split("/"):
        raise VpcError("bad_args", "Only an absolute path without '..'.")
    return path


def new_name(name: str) -> str:
    """A name for a new file or folder (contracts 15)."""
    if name in ("", ".", "..") or "/" in name or any(unicodedata.category(c) == "Cc" for c in name) \
            or len(os.fsencode(name)) > 255:
        raise VpcError("bad_args", "That is no file name.")
    return name


@contextmanager
def parent_of(path: str):
    """(fd of the folder, the name in it). Held open: what happens to the folder's path afterwards cannot turn the
    operation somewhere else. "/" itself is refused."""
    path = os.path.normpath(absolute(path)).rstrip("/")
    if not path:
        raise VpcError("refused", "Not the whole disk.")
    folder, name = os.path.split(path)
    fd = os.open(folder, os.O_RDONLY | os.O_DIRECTORY | os.O_CLOEXEC)
    try:
        yield fd, name
    finally:
        os.close(fd)


def shown(text: str) -> str:
    """For JSON: bytes that are no UTF-8 become U+FFFD."""
    return os.fsencode(text).decode("utf-8", "replace")


def named(key: str, path: str) -> dict:
    """{key: path}, and {key_b: its bytes} when the text cannot say them (contracts 10.3, files)."""
    out = {key: shown(path)}
    if out[key] != path:
        out[f"{key}_b"] = b64u(os.fsencode(path))
    return out


def kind(mode: int) -> str:
    return "dir" if stat.S_ISDIR(mode) else "file" if stat.S_ISREG(mode) else "link" if stat.S_ISLNK(mode) else "other"


def exchange(folder: int, first: str, second: str) -> None:
    """The two names trade their files in one step (renameat2, RENAME_EXCHANGE). Neither is followed."""
    if _libc.renameat2(folder, os.fsencode(first), folder, os.fsencode(second), 2):
        number = ctypes.get_errno()
        raise OSError(number, os.strerror(number))


def noreplace(src_fd: int, src: str, dst_fd: int, dst: str) -> None:
    """rename that never replaces (renameat2, RENAME_NOREPLACE)."""
    if _libc.renameat2(src_fd, os.fsencode(src), dst_fd, os.fsencode(dst), 1) == 0:
        return
    number = ctypes.get_errno()
    if number not in (errno.EINVAL, errno.ENOSYS):
        raise OSError(number, os.strerror(number))
    try:                            # a file system without it (vfat, sshfs)
        os.stat(dst, dir_fd=dst_fd, follow_symlinks=False)
    except FileNotFoundError:
        # shortcut: a name that appears between this look and the rename is replaced; only such file systems
        os.rename(src, dst, src_dir_fd=src_fd, dst_dir_fd=dst_fd)
        return
    raise OSError(errno.EEXIST, os.strerror(errno.EEXIST))


def like(fd: int, source: int, found: os.stat_result, strict: bool = False) -> None:
    """Give the new file the owner, mode and extended attributes of the one it stands for. strict: it replaces
    that very file, so a change of its owner is refused, and one of its group where the group has rights of its own."""
    mode = stat.S_IMODE(found.st_mode)
    try:
        os.fchown(fd, found.st_uid, found.st_gid)
    except PermissionError:
        if strict and found.st_uid != os.geteuid():
            raise VpcError("refused", "It belongs to somebody else; change it as root.",
                           {"reason": "permission"}) from None
        if strict and (mode >> 3) & 7 != mode & 7:      # www-data could not read the page any more
            raise VpcError("refused", "It belongs to a group that you are not in; change it as root.",
                           {"reason": "permission"}) from None
        mode &= ~(stat.S_ISUID | stat.S_ISGID)          # as cp: not for another owner
    try:
        os.fchmod(fd, mode)
    except PermissionError:
        if strict:
            raise                   # a copy goes on without: FAT knows no modes
    with suppress(OSError):         # a file system without them
        for name in os.listxattr(source):
            with suppress(OSError):     # one that only root may set must not cost the others
                os.setxattr(fd, name, os.getxattr(source, name))


def keep_name(folder: int) -> None:
    """A name that was just given or taken in this folder is on the disk too, before anybody hears "saved"."""
    try:
        os.fsync(folder)
    except OSError as error:
        if error.errno not in (errno.EINVAL, errno.ENOSYS, errno.EOPNOTSUPP, errno.EBADF):    # cannot: let be
            raise


def sync_disk(fd: int) -> None:
    """All that was written to the drive that holds `fd` is on it (syncfs)."""
    if _libc.syncfs(fd):
        number = ctypes.get_errno()
        raise OSError(number, os.strerror(number))


def part_name(name: str, ending: str = "vpc-part") -> str:
    """A hidden name beside `name` to write into before the rename; at most 255 bytes."""
    return os.fsdecode(b"." + os.fsencode(name)[:200] + f".{os.urandom(4).hex()}.{ending}".encode())
