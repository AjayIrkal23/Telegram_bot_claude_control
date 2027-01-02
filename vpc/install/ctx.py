"""What every call of a run gets: where the file system begins, who the user is, how a program is started, and what
the run has to remember for its way back (on the disk, so that it holds after a power cut)."""
import hashlib
import json
import os
import subprocess
import time
from dataclasses import dataclass, field
from pathlib import Path
from typing import Callable

from . import fileops, state
from .log import Log

SAFE_PATH = "/usr/local/sbin:/usr/local/bin:/usr/sbin:/usr/bin:/sbin:/bin"


class Failed(Exception):
    """A step did not work; the text is the sentence for him."""


class AptSaysNo(Failed):
    """apt answered, and what stands in the way is on this PC: waiting for the network would not change it."""


def _online(run) -> bool:
    found = run(["ip", "route", "get", "1.1.1.1"], capture_output=True, timeout=10, check=False)
    return found.returncode == 0


@dataclass
class Ctx:
    root: Path                                    # "/" but in a test
    user: str
    uid: int
    gid: int
    home: str                                     # as the plan names it, without `root`
    log: Log = field(default_factory=Log)
    env: dict = field(default_factory=dict)       # added to the environment of every program
    chown: Callable = os.chown
    runner: Callable = subprocess.run
    sleep: Callable = time.sleep
    clock: Callable = time.time
    secret: Callable | None = None                # waits for a secret that the window hands over later
    journal: object = None
    ask: Callable | None = None                   # one line to vpc-root and one back
    online: Callable | None = None
    halt: object = None                           # set by a shutdown: end after the step, the journal stays open

    def path(self, path: str) -> Path:
        return Path(self.root) / path.lstrip("/")

    def sh(self, argv: list, input: str | None = None, env: dict | None = None, timeout: float | None = 60,
           check: bool = True) -> subprocess.CompletedProcess:
        """Never a shell. A secret goes in through `input`, never through `argv` or `env`."""
        full = {"PATH": SAFE_PATH, "LANG": "C.UTF-8", "LC_ALL": "C.UTF-8", "HOME": "/root"} | self.env | (env or {})
        name = os.path.basename(argv[0])
        try:
            done = self.runner(argv, input=input, env=full, capture_output=True, text=True, errors="replace",
                               timeout=timeout, check=False)
        except subprocess.TimeoutExpired:
            raise Failed(f"{name} did not answer within {timeout:g} s.") from None
        except OSError as error:
            raise Failed(f"{name} could not be started: {error.strerror}.") from None
        if done.returncode and check:
            said = (done.stderr or done.stdout or "").strip().splitlines()
            raise Failed(self.log.scrub(f"{name}: {said[-1] if said else f'ended with {done.returncode}'}"))
        return done

    def as_user(self, argv: list, input: str | None = None, timeout: float | None = 60,
                check: bool = True) -> subprocess.CompletedProcess:
        run = f"/run/user/{self.uid}"
        set_ = [f"HOME={self.home}", f"USER={self.user}", f"LOGNAME={self.user}", f"XDG_RUNTIME_DIR={run}",
                f"DBUS_SESSION_BUS_ADDRESS=unix:path={run}/bus"]
        return self.sh(["runuser", "-u", self.user, "--", "env", *set_, *argv], input=input, timeout=timeout,
                       check=check)

    def user_call(self, name: str, args: dict, timeout: float | None = 60):
        """A function of calls_user.py in a process of the user; its arguments go through standard input."""
        program = Path(__file__).with_name("calls_user.py")
        given = json.dumps({"name": name, "args": args, "root": str(self.root), "home": self.home,
                            "user": self.user, "uid": self.uid})
        # the call has a time of its own inside; this one only catches a process that hangs
        done = self.as_user(["/usr/bin/python3", "-I", "-B", str(program)], input=given,
                            timeout=None if timeout is None else timeout + 30, check=False)
        try:
            answer = json.loads(done.stdout.strip().splitlines()[-1])
        except (ValueError, IndexError):
            said = done.stderr.strip().splitlines()
            raise Failed(self.log.scrub(f"{name}: {said[-1] if said else 'no answer'}")) from None
        if "error" in answer:
            raise Failed(self.log.scrub(answer["error"]))
        return answer.get("ok")

    def is_online(self) -> bool:
        return self.online() if self.online else _online(self.runner)

    # ---- what the way back needs, in /var/lib/vpc-setup/undo (0700)

    def _undo(self) -> Path:
        return state.folder(self.root) / "undo"

    def _keep(self, name: str, data) -> None:
        self._undo().mkdir(parents=True, exist_ok=True, mode=0o700)
        fileops.write(self._undo() / name, json.dumps(data).encode(), 0o600)

    def _kept(self, name: str):
        try:
            return json.loads((self._undo() / name).read_text("utf-8"))
        except (OSError, ValueError):
            return None

    def note(self, key: str, *value):
        notes = self._kept("notes.json") or {}
        if value:
            notes[key] = value[0]
            self._keep("notes.json", notes)
        return notes.get(key)

    def old_folder(self, path: str) -> int:
        """The inode of the folder that was at `path` before the run exchanged it (0: none), noted the first time."""
        found = self.note(f"old:{path}")
        if found is None:
            at = self.path(path)
            found = at.stat().st_ino if at.is_dir() else 0
            self.note(f"old:{path}", found)
        return found

    def save(self, path: str, snap: dict) -> None:
        self._keep(hashlib.sha256(path.encode()).hexdigest() + ".json", snap)

    def saved(self, path: str) -> dict | None:
        return self._kept(hashlib.sha256(path.encode()).hexdigest() + ".json")

    def forget_undo(self) -> None:
        fileops.gone(self._undo())
