"""setup.log (contracts 28.2): 0640 with the group of the user. Every secret of the run is taken out of every line,
whoever writes it."""
import os
import time
from pathlib import Path

from .do import HIDDEN


class Log:
    def __init__(self, path: Path | None = None, gid: int | None = None):
        self.path, self.gid, self._secrets = path, gid, set()

    def hide(self, value) -> None:
        """A secret of this run; the parts of a dict or a list too."""
        if isinstance(value, dict):
            for one in value.values():
                self.hide(one)
        elif isinstance(value, (list, tuple)):
            for one in value:
                self.hide(one)
        elif isinstance(value, str) and len(value) >= 4:        # shorter would hide letters of every word
            self._secrets.add(value)

    def scrub(self, text: str) -> str:
        for secret in sorted(self._secrets, key=len, reverse=True):
            text = text.replace(secret, HIDDEN)
        return text

    def line(self, text: str) -> None:
        if self.path is None:
            return
        self.path.parent.mkdir(parents=True, exist_ok=True)
        fd = os.open(self.path, os.O_WRONLY | os.O_APPEND | os.O_CREAT | os.O_NOFOLLOW, 0o640)
        try:
            os.fchmod(fd, 0o640)
            if self.gid is not None and os.geteuid() == 0:
                os.fchown(fd, 0, self.gid)
            os.write(fd, f"{time.strftime('%Y-%m-%d %H:%M:%S')} {self.scrub(text)}\n".encode("utf-8", "replace"))
        finally:
            os.close(fd)

    def text(self) -> str:
        try:
            return self.path.read_text("utf-8", "replace") if self.path else ""
        except OSError:
            return ""
