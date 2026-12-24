"""Settings, small files and time (contracts 2). In test mode every wait follows a clock that a test can move."""
import asyncio
import json
import logging
import os
import tempfile
import time
from pathlib import Path

log = logging.getLogger("vpc.agent")
TEST_KEYS = ("state_dir", "clock", "fixtures", "env", "screen_cmd", "door_bin", "door_args")


def testing() -> bool:
    return os.environ.get("VPC_TEST") == "1" and os.geteuid() != 0


def load() -> dict:
    test = testing()
    path = (os.environ.get("VPC_AGENT_CONFIG") if test else None) or os.path.expanduser("~/.config/vpc/agent.json")
    config = json.loads(Path(path).read_text("utf-8"))
    if not test:
        for key in TEST_KEYS:
            config.pop(key, None)
    return config | {"path": path}


def complete(config: dict) -> dict:
    """With `state_dir` and `run_dir` (the folder of the sockets), which the installed settings do not name."""
    runtime = os.environ.get("XDG_RUNTIME_DIR") or f"/run/user/{os.getuid()}"
    defaults = {"state_dir": os.path.expanduser("~/.local/state/vpc"), "root_socket": "/run/vpc/root.sock",
                "web_root": "/opt/vpc/web", "door_bin": "/opt/vpc/door/vpc-door", "origins": [], "wake": {}}
    return defaults | {"run_dir": config.get("state_dir") or f"{runtime}/vpc"} | config


def read_json(path, default):
    """What lies in the file, or `default`. A file that cannot be read is said, never overwritten in silence."""
    try:
        return json.loads(Path(path).read_text("utf-8"))
    except FileNotFoundError:
        return default
    except (OSError, ValueError) as error:
        log.error("%s cannot be read (%s)", path, type(error).__name__)
        return default


def write_json(path, data) -> None:
    """Whole or not at all, and on the disk when it returns."""
    folder = os.path.dirname(path)
    os.makedirs(folder, 0o700, exist_ok=True)
    fd, beside = tempfile.mkstemp(dir=folder, prefix=".new-")           # 0600
    try:
        with os.fdopen(fd, "w", encoding="utf-8") as file:
            json.dump(data, file)
            file.flush()
            os.fsync(file.fileno())
        os.replace(beside, path)
    except BaseException:
        os.unlink(beside)
        raise


class Saved(dict):
    """A dict that is written to its file at every change of its own keys (not of what lies inside a value)."""

    def __init__(self, path: str):
        found = read_json(path, {})
        super().__init__(found if isinstance(found, dict) else {})
        self.path = path

    def save(self) -> None:
        write_json(self.path, self)

    def __setitem__(self, key, value):
        super().__setitem__(key, value)
        self.save()

    def __delitem__(self, key):
        super().__delitem__(key)
        self.save()

    def pop(self, *args):
        value = super().pop(*args)
        self.save()
        return value

    def setdefault(self, key, default=None):
        value = super().setdefault(key, default)
        self.save()
        return value

    def update(self, *args, **kwargs):
        super().update(*args, **kwargs)
        self.save()

    def clear(self):
        super().clear()
        self.save()


class Clock:
    """now() is the time of day, mono() never jumps. With `path` (test mode) the seconds in that file are added, and
    every wait looks at it again after `poll` seconds."""

    def __init__(self, path: str | None = None, poll: float = 1.0):
        self.path, self.poll = path, poll

    def _shift(self) -> float:
        if not self.path:
            return 0.0
        try:
            return float(Path(self.path).read_text() or 0)
        except (OSError, ValueError):
            return 0.0

    def now(self) -> float:
        return time.time() + self._shift()

    def mono(self) -> float:
        return time.monotonic() + self._shift()

    async def sleep(self, seconds: float) -> None:
        until = self.mono() + seconds
        while (left := until - self.mono()) > 0:
            await asyncio.sleep(min(left, self.poll) if self.path else left)

    async def wait(self, event: asyncio.Event, seconds: float) -> bool:
        """True when the event came in time."""
        timer = asyncio.ensure_future(self.sleep(seconds))
        seen = asyncio.ensure_future(event.wait())
        try:
            await asyncio.wait({timer, seen}, return_when=asyncio.FIRST_COMPLETED)
            return event.is_set()
        finally:
            timer.cancel()
            seen.cancel()
