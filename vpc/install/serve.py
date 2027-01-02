"""The socket of a run (contracts 28.2): one JSON line for a request, one for the answer. It takes the user of the run
and root, and only these requests. Page, terminal and a second start are nothing but its display."""
import hmac
import json
import socket
import struct
import threading
import time

from .steps import switched

IDLE = 30 * 60
REQUESTS = {"state": (), "progress": ("after", "wait"), "stop": (), "tests": (), "retest": ("id",), "pair": (),
            "log": (), "secret": ("id", "value", "ticket"), "end": ()}
ASKED = ("pin", "password")                   # the only secrets that a run asks for again
NOT_YOURS = ("Only the window that started this run can give it. To keep what is done, end the run with "
             "'sudo systemctl stop vpc-setup', then start the setup again and choose Go on.")


class Running:
    """What the window can ask of the run."""

    def __init__(self, kind: str, ctx, facts: dict, answers: dict, todo: list, clock=time.monotonic, ticket: str = ""):
        self.kind, self.ctx, self.facts, self.answers = kind, ctx, facts, answers
        self.ticket = ticket                       # of the window that started the run
        self.rows = [{"n": n, "state": "waiting", "say": do.say} for n, do in enumerate(todo, 1)]
        self.seen, self.ended, self.error, self.now = 0, None, "", {"step": 0, "say": ""}
        self.clock, self.ended_at = clock, 0.0
        self.stopped, self.closed = threading.Event(), threading.Event()
        self.news = threading.Condition()
        self.given: dict = {}
        self.put_back = True                       # False: not all of it; None: there was nothing to put back
        self.done = ""                             # after a removal: what the bot does now
        self.stays = switched.lines(kind, switched.staging(kind, answers, facts), facts)    # what stays switched off

    def say(self, n: int, state: str, line: str) -> None:
        with self.news:
            if 0 < n <= len(self.rows):
                row = self.rows[n - 1]
                row["state"] = state
                if line and line != row["say"]:
                    row["line"] = self.ctx.log.scrub(line)
                self.now = {"step": n, "say": row["say"]}
            self.seen += 1
            self.news.notify_all()

    def end_run(self, ok: bool, error: str, put_back: bool | None = True) -> None:
        with self.news:
            # without an error it was [Put everything back]: he stopped the setup, nothing failed
            self.ended = "ok" if ok else "stopped" if self.stopped.is_set() or not error else "failed"
            self.ended_at, self.put_back = self.clock(), put_back
            self.error, self.seen = self.ctx.log.scrub(error), self.seen + 1
            self.news.notify_all()

    def wait_secret(self, name: str) -> str:
        """The run waits here until the window has handed the secret over, is told to stop, or the PC shuts down."""
        with self.news:
            self.now["asks"] = name
            self.seen += 1
            self.news.notify_all()
            halt = getattr(self.ctx, "halt", None)
            while name not in self.given and not self.stopped.is_set() and not (halt and halt.is_set()):
                self.news.wait(1)
            self.now.pop("asks", None)
        if name not in self.given:
            raise RuntimeError("Stopped before it was given.")
        return self.given[name]

    # ---- the requests

    def state(self) -> dict:
        at = "running" if not self.ended else "done" if self.ended == "ok" else "failed"
        return {"at": at, "kind": self.kind, "of": len(self.rows), **self.now}

    def progress(self, after: int = 0, wait: float = 0) -> dict:
        with self.news:
            self.news.wait_for(lambda: self.seen > after or self.ended, min(float(wait), 20))
            found = {"rows": [dict(row) for row in self.rows], "ended": self.ended, "seen": self.seen}
            if self.error:
                found["error"] = self.error
            if self.ended not in (None, "ok"):
                found["put_back"] = self.put_back
            elif self.ended:
                found |= {key: value for key, value in (("done", self.done), ("stays", self.stays)) if value}
            if "asks" in self.now:
                found["asks"] = self.now["asks"]
            return found

    def stop(self) -> bool:
        self.stopped.set()
        return True

    def tests(self) -> dict:
        from . import verify
        old = {"old_bot_back": True} if getattr(self.ctx, "old_bot_back", False) else {}
        return {"rows": verify.tests(self.facts | old, self.answers), "stays": self.stays}

    def retest(self, id: str) -> dict:
        from . import verify
        return verify.one(id)

    def pair(self) -> dict:
        """Only for the first phone, and only for a while: this socket answers the login, which others may share."""
        from .calls_vpc import admin
        over = self.ended and self.clock() - self.ended_at > IDLE
        if over or admin(self.ctx, {"cmd": "devices", "args": {}}).get("rows"):
            raise ValueError("A code is given here only for the first phone. For another one: sudo vpc pair")
        return admin(self.ctx, {"cmd": "pair", "args": {}})

    def log(self) -> str:
        return self.ctx.log.text()

    def secret(self, id: str, value: str, ticket: str = "") -> bool:
        if not self.ticket or not hmac.compare_digest(str(ticket).encode(), self.ticket.encode()):
            raise ValueError(NOT_YOURS)
        if id not in ASKED or not isinstance(value, str):
            raise ValueError("That is not asked for.")
        self.ctx.log.hide(value)
        with self.news:
            self.given[id] = value
            self.news.notify_all()
        return True

    def end(self) -> bool:
        if not self.ended:
            raise ValueError("The setup is still running.")
        self.closed.set()
        return True


def answer(run: Running, raw: bytes) -> dict:
    try:
        asked = json.loads(raw)
        op = asked.pop("op")
        if op not in REQUESTS or set(asked) - set(REQUESTS[op]):
            return {"ok": False, "code": "unknown", "msg": "The setup does not know that."}
        return {"ok": True, "data": getattr(run, op)(**asked)}
    except Exception as error:                  # noqa: BLE001 - the window has to hear what it was
        return {"ok": False, "code": "failed", "msg": run.ctx.log.scrub(str(error) or type(error).__name__)}


def _one(run: Running, conn: socket.socket, allowed: set, seen: list) -> None:
    with conn:
        conn.settimeout(40)
        uid = struct.unpack("3i", conn.getsockopt(socket.SOL_SOCKET, socket.SO_PEERCRED, 12))[1]
        if uid not in allowed:
            return                              # another user of this PC gets no answer at all
        seen[0] = time.monotonic()
        try:
            with conn.makefile("rb") as lines:
                raw = lines.readline(1 << 16)
            conn.sendall((json.dumps(answer(run, raw)) + "\n").encode())
        except OSError:
            pass


def serve(run: Running, sock: socket.socket, allowed: set | None = None, idle: float = IDLE) -> None:
    """Until `end`, or 30 minutes after the last request when no step runs."""
    allowed = {run.ctx.uid, 0} if allowed is None else allowed
    seen = [time.monotonic()]
    sock.settimeout(0.5)
    while not run.closed.is_set() and (not run.ended or time.monotonic() - seen[0] < idle):
        try:
            conn, _ = sock.accept()
        except socket.timeout:
            continue
        except OSError:
            break
        threading.Thread(target=_one, args=(run, conn, allowed, seen), daemon=True).start()
