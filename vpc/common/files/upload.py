"""PUT /up/<token> (contracts 15): the bytes gather in a hidden part file that says by its name which file it
belongs to, and become the file only when all are there."""
import fcntl
import hashlib
import os
import re
import stat

from ..protocol import VpcError
from .paths import absolute, errors, like, new_name, noreplace, shown


class Upload:
    """offset: where the body has to go on. write() the body, then finish()."""

    def __init__(self, dir: str, name: str, size: int, mtime: int, overwrite: bool = False):
        if size < 0 or mtime < 0:
            raise VpcError("bad_args", "No such size or time.")
        self.name, self.size, self.overwrite = new_name(name), size, overwrite
        self.path = os.path.join(os.path.realpath(absolute(dir)), name)
        self.fd = self.folder = -1
        tail = f".{size}-{mtime}.vpc-part"
        stem = os.fsencode(name)
        if len(stem) + len(tail) > 254:          # cut, and told apart by the whole name: two are never joined
            stem = stem[:254 - len(tail) - 9] + b"~" + hashlib.sha256(stem).hexdigest()[:8].encode()
        stem = "." + os.fsdecode(stem)
        self.part = stem + tail
        try:
            with errors():
                self.folder = os.open(os.path.dirname(self.path), os.O_RDONLY | os.O_DIRECTORY)
                self._target()
                for other in os.listdir(self.folder):
                    if other != self.part and re.fullmatch(re.escape(stem) + r"\.\d+-\d+\.vpc-part", other):
                        os.unlink(other, dir_fd=self.folder)
                self.fd = self._open()
                self._lock()
                self.offset = os.fstat(self.fd).st_size
                if self.offset > size:
                    os.ftruncate(self.fd, 0)
                    self.offset = 0
                room = os.fstatvfs(self.folder)
                if size - self.offset > room.f_bavail * room.f_frsize:
                    if not self.offset:
                        os.unlink(self.part, dir_fd=self.folder)
                    raise VpcError("failed", "The disk is full.", {"reason": "full"})
        except BaseException:
            self.close()
            raise

    def _lock(self) -> None:
        try:
            fcntl.flock(self.fd, fcntl.LOCK_EX | fcntl.LOCK_NB)
        except BlockingIOError:
            raise VpcError("busy", "This file is being uploaded already.") from None

    def _target(self) -> os.stat_result | None:
        try:
            found = os.stat(self.name, dir_fd=self.folder, follow_symlinks=False)
        except FileNotFoundError:
            return None
        if stat.S_ISLNK(found.st_mode):
            raise VpcError("refused", "That name is a link.", {"reason": "link"})
        if not stat.S_ISREG(found.st_mode) or not self.overwrite:
            raise VpcError("refused", "There is already something with that name.", {"reason": "exists"})
        return found

    def _open(self) -> int:
        flags = os.O_RDWR | os.O_NOFOLLOW | os.O_NONBLOCK
        try:
            return os.open(self.part, flags | os.O_CREAT | os.O_EXCL, 0o666, dir_fd=self.folder)
        except FileExistsError:
            fd = os.open(self.part, flags, dir_fd=self.folder)
        found = os.fstat(fd)
        if not stat.S_ISREG(found.st_mode) or found.st_uid != os.geteuid() or found.st_nlink != 1:
            os.close(fd)
            raise VpcError("refused", "A file of somebody else is in the way.", {"reason": "permission"})
        return fd

    def write(self, data: bytes) -> None:
        if self.offset + len(data) > self.size:
            raise VpcError("bad_args", "More bytes than the file holds.")
        view = memoryview(data)
        try:
            with errors():
                while view:
                    count = os.pwrite(self.fd, view, self.offset)
                    self.offset += count
                    view = view[count:]
        except VpcError as error:
            if error.extra.get("reason") == "full":          # a part on a full disk would keep it full
                os.unlink(self.part, dir_fd=self.folder)
                self.close()
            raise

    def finish(self) -> dict:
        """{"saved": path}, or {"offset": m} when the body ended early."""
        if self.offset < self.size:
            offset = self.offset
            self.close()
            return {"offset": offset}
        try:
            with errors():
                old = self._target()
                if old:
                    source = os.open(self.name, os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK, dir_fd=self.folder)
                    try:
                        like(self.fd, source, old)
                    finally:
                        os.close(source)
                os.fsync(self.fd)
                if old:
                    os.replace(self.part, self.name, src_dir_fd=self.folder, dst_dir_fd=self.folder)
                else:
                    noreplace(self.folder, self.part, self.folder, self.name)
        finally:
            self.close()
        return {"saved": shown(self.path)}

    def close(self) -> None:
        """Keeps the part, so that the upload can go on."""
        for name in ("fd", "folder"):
            if getattr(self, name) >= 0:
                os.close(getattr(self, name))
                setattr(self, name, -1)
