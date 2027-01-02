"""The one session of the pages (contracts 28.5): its key and cookie, its clocks, its end, and which request is which
method of Setup."""
import base64
import os
import re
import secrets
import threading
import time
from pathlib import Path

from . import remote, second
from .answering import Refused

SMALL = "docketrun-assist-setup.html"
SIGN, IDLE = 60, 30 * 60
CALLS = {("POST", "choose"): lambda s, a: s.choose(str(a.get("what")), bool(a.get("purge"))),
         ("POST", "check"): lambda s, a: s.check(str(a.get("id")), a.get("value")),
         ("POST", "start"): lambda s, a: s.start(bool(a.get("again"))),
         ("POST", "plan"): lambda s, a: s.plan(a.get("answers") or {}),
         ("POST", "run"): lambda s, a: s.run() or {},
         ("POST", "stop"): lambda s, a: s.stop() or {},
         ("POST", "retest"): lambda s, a: s.retest(str(a.get("id"))),
         ("POST", "pair"): lambda s, a: s.pair(),
         ("POST", "end"): lambda s, a: s.end() or {},
         ("GET", "state"): lambda s, a: s.state(),
         ("GET", "progress"): lambda s, a: s.progress(int(a.get("after", 0)), 20),
         ("GET", "tests"): lambda s, a: s.tests(),
         ("GET", "log"): lambda s, a: s.log()}
UNLOCKED = ("state", "progress", "stop", "tests", "log")    # they may come while another request is being answered


def b64u(data: bytes) -> str:
    return base64.urlsafe_b64encode(data).rstrip(b"=").decode()


class App:
    def __init__(self, setup, home: Path, build: str, clock=time.monotonic, seat: str | None = None):
        self.setup, self.home, self.build, self.clock = setup, Path(home), build, clock
        self.seat = seat or second.origin()
        self.lock, self.done = threading.RLock(), threading.Event()
        self.port, self.ended, self.asked = 0, None, False
        self.new_key()

    def new_key(self) -> str:
        """A new start: the old cookie is worthless. Answers the address that opens the session once."""
        key = secrets.token_bytes(32)
        self.open_key, self.proof, self.cookie = b64u(key[:16]), key[16:], None
        self.opened, self.started = False, self.clock()
        self.last = self.tap = self.started
        return f"http://127.0.0.1:{self.port}/#{b64u(key)}"

    def second(self, build: str, seat: str) -> dict:
        """What another start is told (second.py)."""
        def number(one: str) -> list[int]:          # "….10" comes after "….2"
            return [int(part) for part in re.findall(r"\d+", one)]
        with self.lock:
            if number(build) > number(self.build) and not self.setup.remote_runs():
                self.done.set()
                return {"quit": True}
            if seat != self.seat and self.opened and self.clock() - self.last < SIGN:
                return {"refused": second.SOMEBODY}
            self.seat = seat
            return {"url": self.new_key()}

    def write_small(self, url: str) -> Path:
        """Every user of the PC can read a command line, so the browser is started with a file of his."""
        path = self.home / SMALL
        path.unlink(missing_ok=True)
        fd = os.open(path, os.O_WRONLY | os.O_CREAT | os.O_EXCL | os.O_NOFOLLOW, 0o600)
        with os.fdopen(fd, "w") as out:
            out.write(f'<!doctype html><meta charset="utf-8"><meta http-equiv="refresh" content="0;url={url}">'
                      f'<title>Docketrun Assist</title><p><a href="{url}">Open the setup</a></p>\n')
        return path

    def drop_small(self) -> None:
        (self.home / SMALL).unlink(missing_ok=True)

    def over(self) -> bool:
        """Whether nobody is there any more. A run goes on without this program."""
        now = self.clock()
        if self.done.is_set():
            return True
        if self.opened and now - self.last > SIGN:
            return True
        return now - self.tap > IDLE and not self.setup.remote_runs()

    def outcome(self) -> int:
        """The exit code (28.2)."""
        if self.ended in ("failed", "stopped"):
            return 1 if self.ended == "failed" else 3
        try:
            at = self.setup.state().get("at")
        except remote.Refused:
            at = None
        if self.ended == "ok" or at in ("done", "running", "menu"):
            return 0
        if at == "failed":
            return 1
        return 2 if self.setup.refusal() else 3

    def answer(self, method: str, name: str, args: dict) -> object:
        call = CALLS.get((method, name))
        if not call:
            raise Refused("There is no such request.", "unknown")
        if name in UNLOCKED:
            found = call(self.setup, args)
        else:
            with self.lock:
                found = call(self.setup, args)
        if name == "progress" and found.get("ended"):
            self.ended = found["ended"]
        if name == "end":
            self.done.set()
        return found
