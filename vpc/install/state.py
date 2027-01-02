"""The files of /var/lib/vpc-setup (contracts 28.2) and the one lock of all runs. `root` is the root of the file
system, so that a test can have one of its own."""
import fcntl
import json
import os
import time
from contextlib import contextmanager
from pathlib import Path

from . import fileops

FOLDER = "var/lib/vpc-setup"
LOCK = "run/vpc-setup.lock"


class Busy(Exception):
    def __init__(self):
        super().__init__("Another setup is running on this PC.")


def folder(root: Path) -> Path:
    return Path(root) / FOLDER


def _json(path: Path) -> dict | None:
    try:
        found = json.loads(path.read_text("utf-8"))
    except (OSError, ValueError):
        return None
    return found if isinstance(found, dict) else None


def read_state(root: Path) -> dict | None:
    return _json(folder(root) / "state.json")


def write_state(root: Path, **changes) -> dict:
    """state.json holds no secret: the program reads it as the user before it asks for the password."""
    found = read_state(root) or {"kind": "", "step": 0, "of": 0, "say": "", "user": "", "state": "running",
                                 "direction": "on", "at": 0, "kept": None}
    found |= changes | {"at": int(time.time())}
    folder(root).mkdir(parents=True, exist_ok=True, mode=0o755)
    fileops.write(folder(root) / "state.json", (json.dumps(found) + "\n").encode(), 0o644)
    return found


def is_broken(root: Path, found: dict) -> bool:
    """`found`: state.json. `running` and `removing` without the journal are what a cut leaves right at the end of a
    run (contracts 28.2)."""
    at = found.get("state")
    return at == "broken" or at in ("running", "removing") and (folder(root) / "journal").is_file()


def broken(run: dict) -> str:
    """What he has to do about a run that was broken off (contracts 28.2): the command, and the buttons it offers."""
    removal = run.get("kind") == "remove"
    ways = "Finish removing" if removal else "Finish putting back" if run.get("direction") == "back" else \
        "Go on or Put everything back"
    return f"A {'removal' if removal else 'setup'} was broken off. At this PC: sudo vpc setup, then choose {ways}."


def kept(root: Path) -> dict | None:
    """What a removal without purge left for the next setup. Only root can read it."""
    return _json(folder(root) / "kept.json")


@contextmanager
def lock(root: Path):
    """0600, so that no other user can hold it. Raises Busy when a run holds it."""
    path = Path(root) / LOCK
    path.parent.mkdir(parents=True, exist_ok=True)
    fd = os.open(path, os.O_RDWR | os.O_CREAT | os.O_NOFOLLOW | os.O_CLOEXEC, 0o600)
    try:
        try:
            fcntl.flock(fd, fcntl.LOCK_EX | fcntl.LOCK_NB)
        except OSError:
            raise Busy() from None
        yield
    finally:
        os.close(fd)
