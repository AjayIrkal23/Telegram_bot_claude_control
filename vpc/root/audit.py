"""The audit log (contracts 16): one JSON object a line, chained by the SHA-256 of the line before, in one file a
month that only grows. The same line goes to the journal.

A line that the disk does not take waits in memory and is written later, in its place: what he does goes on, because
freeing the full disk may be just that. A line that a power cut left in half stays, and the next one chains over it."""
import fcntl
import grp
import hashlib
import json
import os
import re
import struct
import sys
import time
from pathlib import Path

from vpc.common import mask

from .auditlimit import Limit

EVENTS = {"start", "auth", "auth_fail", "unlock", "unlock_fail", "lock", "lock_all", "pair", "web_ask", "web_approve",
          "web_deny", "remove", "act", "act_fail", "use", "screen_open", "screen_close", "listen", "camera",
          "change_kept", "change_reverted", "off", "on", "talk_open", "talk_close", "login", "login_fail", "signout",
          "pc_join", "join_try", "pc_leave", "pc_name", "invite", "bot_token"}
DETAIL_MAX, WAITING_MAX = 4096, 1 << 20
LOGIN_FAILS = 20                        # lines an hour: a stranger must not fill the disk with them
AGENT_LINES = 300                       # lines a minute of the agent's log op (contracts 8)
# These have that many of their own: no flood of other lines may hide who looks or listens, or a stranger's try to join
LOOKS = {"camera", "listen", "screen_open", "screen_close", "talk_open", "talk_close", "join_try"}
_NAME = re.compile(r"audit-\d{4}-\d\d\.log")
_GETFLAGS, _SETFLAGS, _APPEND = 0x80086601, 0x40086602, 0x20            # chattr +a


def journal(text: str) -> None:
    """systemd takes standard error into the journal. Nobody listening is no reason to stop."""
    try:
        print(text, file=sys.stderr, flush=True)
    except (OSError, ValueError):
        pass


def _hash(line: bytes) -> str:
    return hashlib.sha256(line).hexdigest()


def _record(line: bytes) -> dict | None:
    try:
        data = json.loads(line)
    except (ValueError, RecursionError):
        return None
    return data if isinstance(data, dict) and type(data.get("seq")) is int else None


def _backwards(path: Path, size: int = 65536):
    """The lines of a file, the last one first."""
    with open(path, "rb") as file:
        at, rest = file.seek(0, os.SEEK_END), b""
        while at:
            step = min(size, at)
            at -= step
            file.seek(at)
            head, *lines = (file.read(step) + rest).split(b"\n")
            yield from (line for line in reversed(lines) if line)
            rest = head
        if rest:
            yield rest


class Audit:
    def __init__(self, folder: Path, pc: str, clock):
        self.folder, self.pc, self.clock = folder, pc, clock
        folder.mkdir(parents=True, exist_ok=True, mode=0o750)
        self._waiting = b""             # the end of the log that the disk has not taken yet
        self.seq, self.prev, self.lost = 0, "", 0
        self._fails = Limit(folder / "left-out-sign-ins", LOGIN_FAILS, 3600, clock)
        self._agent = Limit(folder / "left-out-agent", AGENT_LINES, 60, clock)
        self._looks = Limit(folder / "left-out-looks", AGENT_LINES, 60, clock)
        files = self._files()
        self._target = files[-1] if files else self._path()
        for path in reversed(files):
            last = next(_backwards(path), None)
            if last is not None:
                self.prev = _hash(last)
                break
        for path in reversed(files):
            if found := next((r for r in map(_record, _backwards(path)) if r), None):
                self.seq = found["seq"]
                break
        if files and self._cut(files[-1]):
            self._waiting = b"\n"

    def _files(self) -> list[Path]:
        try:
            return sorted(p for p in self.folder.iterdir() if _NAME.fullmatch(p.name))
        except OSError:                 # somebody has cleared the folder away: write() makes it anew
            return []

    @staticmethod
    def _cut(path: Path) -> bool:
        with open(path, "rb") as file:
            if not file.seek(0, os.SEEK_END):
                return False
            file.seek(-1, os.SEEK_END)
            return file.read(1) != b"\n"

    def _path(self) -> Path:
        """This month's file. When the clock went back to an older month, the newest one goes on."""
        now = self.folder / time.strftime("audit-%Y-%m.log", time.localtime(self.clock.wall()))
        return max([now, *self._files()[-1:]])

    def _open(self, path: Path) -> int:
        flags = os.O_WRONLY | os.O_APPEND | os.O_NOFOLLOW | os.O_CLOEXEC
        try:
            return os.open(path, flags)
        except FileNotFoundError:
            self.folder.mkdir(parents=True, exist_ok=True, mode=0o750)
            fd = os.open(path, flags | os.O_CREAT | os.O_EXCL, 0o600)
        try:
            if os.geteuid() == 0:
                os.fchown(fd, 0, grp.getgrnam("adm").gr_gid)
            os.fchmod(fd, 0o640)
            now = struct.unpack("i", fcntl.ioctl(fd, _GETFLAGS, b"\0" * 4))[0]
            fcntl.ioctl(fd, _SETFLAGS, struct.pack("i", now | _APPEND))
        except (OSError, KeyError):
            pass                        # a file system without the flag, or a test that is not root
        return fd

    def _flush(self) -> None:
        try:
            fd = self._open(self._target)
        except OSError:
            return
        try:
            while self._waiting:
                self._waiting = self._waiting[os.write(fd, self._waiting):]
        except OSError:
            pass                        # full: the rest follows with the next line
        finally:
            os.close(fd)

    def sweep(self) -> None:
        """What waits for room goes out as soon as there is some: without this a stop before the next line loses it."""
        if self._waiting:
            self._flush()
        for limit in (self._fails, self._agent, self._looks):
            if count := limit.owed():
                # The detail of `use` is {act, args} (contracts 16) and a page shows nothing else of it; "?": no one action
                self.write(limit.ev, {"act": "?", "args": {"left_out": f"{count} more were left out"}}
                           if limit.ev == "use" else {"more": count})

    def from_agent(self, ev: str, detail: dict, device: str | None) -> None:
        """A line of the agent's log op."""
        if (self._looks if ev in LOOKS else self._agent).takes(ev):
            self.write(ev, detail, device)

    def write(self, ev: str,detail: dict | None = None, device: str | None = None) -> None:
        """detail: short texts and numbers; for act, act_fail and use {act, args, code?}. Masked here, whoever calls."""
        if ev not in EVENTS:
            raise ValueError("no such event")
        if ev == "login_fail" and not self._fails.takes(ev):
            return
        detail = dict(detail or {})
        args = detail.pop("args", None)
        clean = mask.args(ev, detail)
        if args is not None:
            clean["args"] = mask.args(str(detail.get("act")), args)
        if len(json.dumps(clean)) > DETAIL_MAX:
            clean = {"act": clean.get("act"), "cut": True}
        if self.lost:
            clean["lost"] = self.lost   # so many lines before this one found no room
        line = json.dumps({"seq": self.seq + 1, "ts": round(self.clock.wall()), "pc": self.pc, "device": device,
                           "ev": ev, "detail": clean, "prev": self.prev}, separators=(",", ":")).encode()
        journal("audit " + line.decode())
        if len(self._waiting) + len(line) > WAITING_MAX:
            self.lost += 1
            return
        self.seq, self.prev, self.lost = self.seq + 1, _hash(line), 0
        if not self._waiting:           # half a line is finished where it began, also over the end of a month
            self._target = self._path()
        self._waiting += line + b"\n"
        self._flush()

    def rows(self, before: int | None, limit: int) -> dict:
        """The answer of vpc.audit, without the labels. Reads files: call it in a thread."""
        found = []
        for path in reversed(self._files()):
            for record in map(_record, _backwards(path)):
                if record and (before is None or record["seq"] < before):
                    found.append({k: record.get(k) for k in ("seq", "ts", "device", "ev", "detail")})
                    if len(found) > limit:
                        return {"rows": found[:limit], "more": True}
        return {"rows": found, "more": False}

    def verify(self) -> dict:
        """Whether every line follows the one before. `cut` lines are what a power cut left; nothing but a line that
        chains over them makes them so. Older months may have been deleted: the first line that is there begins. The
        last one has to be the last that was written."""
        seq = prev = broken = None
        lines = cut = 0
        half = False
        for path in self._files():
            for line in path.read_bytes().split(b"\n"):
                if not line:
                    continue
                lines += 1
                record = _record(line)
                half = record is None
                if half:
                    cut += 1
                elif broken is None and prev is not None and record.get("prev") != prev:
                    broken = record["seq"]
                elif broken is None and seq is not None and record["seq"] != seq + 1:
                    broken = record["seq"]
                seq, prev = record["seq"] if record else seq, _hash(line)
        if self._waiting:               # a full disk: the rest of the last line is still to come
            cut -= half
        elif broken is None and (half or (prev or "") != self.prev):
            broken = seq or 0           # the last line is no line, or lines are missing at the end
        return {"ok": broken is None, "lines": lines, "cut": cut, "broken": broken}
