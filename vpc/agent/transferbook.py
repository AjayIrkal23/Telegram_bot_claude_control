"""The book of what went through (contracts 22.1): the topic `transfers`. It holds names, folders, sizes, times and how
each ended, never a content and never an address that still works. An upload whose body has ended early waits in it for
a day; then its part file goes."""

import asyncio
import hashlib
import os
import stat

from ..common.files.paths import named, shown
from ..common.protocol import lp
from .config import read_json, write_json
from .env import in_thread

KEPT, SHOWN = 200, 60  # rows that stay, and those that the topic sends (contracts: at most 100)
DAY, BROKEN = 86400, 900  # seconds for which the rest of an upload, and of a download, is waited for
UPLOAD = 12 * 3600  # seconds for which the address of an upload is good
QUIET = 90
OPEN = ("running", "waiting")
# what the code counts on in every row of the file: with one that lacks it the agent would not start
SHAPE = {"id": str, "dir": str, "name": str, "state": str, "parts": list, "started": int, "done": int, "at": (int, float)}
PUBLIC = (
    "id",
    "dir",
    "name",
    "folder",
    "folder_b",
    "size",
    "done",
    "state",
    "via",
    "device",
    "started",
    "ended",
    "code",
    "checked",
    "root",
    "peer",
    "files",
    "files_done",
    "over",
    "left",
    "now",
)


def id_of(folder: str, name: str, size: int, mtime: int) -> str:
    """The same file for the same place is the same row, also when it goes on tomorrow."""
    return hashlib.sha256(lp(os.fsencode(folder), name, str(size), str(mtime))).hexdigest()[:12]


def drop_part(path: str) -> None:
    """Only ever a part file of ours, whatever stands in the book."""
    try:
        found = os.lstat(path)
        if path.endswith(".vpc-part") and stat.S_ISREG(found.st_mode) and found.st_uid == os.geteuid():
            os.unlink(path)
    except OSError:
        pass


class Book:
    def __init__(self, clock, path: str, spawn):
        self.clock, self.path, self._spawn = clock, path, spawn
        found = read_json(path, {})
        found = found if isinstance(found, dict) else {}
        cleared, kept = found.get("cleared"), found.get("rows")
        # rows of the chat that ended before it are not shown: that book is the bot's
        self.cleared = cleared if isinstance(cleared, int) else 0
        self.rows: dict[str, dict] = {
            row["id"]: row
            for row in (kept if isinstance(kept, list) else [])
            if isinstance(row, dict) and all(isinstance(row.get(key), kind) for key, kind in SHAPE.items())
        }
        self.news = asyncio.Event()  # replaced at every change; who waits holds the one that he saw
        self._saving, self._changed = None, False
        self._writing = asyncio.Lock()  # else an older state could reach the disk after a newer one
        for row in self.rows.values():
            if row["state"] == "running":  # the agent ended in the middle of it
                self._cut(row)

    @staticmethod
    def _cut(row: dict) -> None:
        up = row["dir"] == "up"
        row.update({"state": "waiting"} if up else {"state": "failed", "code": "cut"})
        if up and row.get("parts") and "files" not in row:
            row["done"] = max((os.path.getsize(part) for part in row["parts"] if os.path.exists(part)), default=0)

    # what the transfers tell

    def begin(self, id: str, way: str, name: str, folder: str, size: int, **more) -> dict:
        """A new row, or the old one when it goes on. It moves to the top."""
        old = self.rows.pop(id, None)
        row = old if old and old["state"] in OPEN else {"started": int(self.clock.now()), "done": 0, "parts": []}
        row.update(
            id=id,
            dir=way,
            name=shown(name),
            size=size,
            via="app",
            state="running",
            ended=None,
            **named("folder", folder),
            **more,
        )
        row.pop("code", None)
        self.rows[id] = row
        self._touch(row)
        return row

    def move(self, row: dict, done: int) -> None:
        row["done"] = done
        self._touch(row, save=False)

    def end(self, row: dict, state: str, code: str | None = None) -> None:
        row["state"] = state
        if code:
            row["code"] = code
        if state != "waiting":
            row["ended"] = int(self.clock.now())
        self._touch(row)

    def _touch(self, row: dict, save: bool = True) -> None:
        row["at"] = self.clock.now()
        self._tell()
        if save:
            self.save_soon()

    def _tell(self) -> None:
        seen, self.news = self.news, asyncio.Event()
        seen.set()

    # what he does with it

    def cancel(self, row: dict) -> list[str]:
        """The part files that have to go, after whoever writes them has stopped."""
        self.end(row, "cancelled")
        return self._left([row])

    def clear(self) -> list[str]:
        """Takes what is over off the list, and says which part files nobody will go on with."""
        over = [row for row in self.rows.values() if row["state"] not in OPEN]
        self.rows = {id: row for id, row in self.rows.items() if row["state"] in OPEN}
        self.cleared = int(self.clock.now())
        self._tell()
        self.save_soon()
        return self._left(over)

    def _left(self, rows: list[dict]) -> list[str]:
        """Takes the part files of these rows, without those that another one goes on with: a copy that he paused and
        went on with is two rows, and both know the same part."""
        held = {part for row in self.rows.values() if row["state"] in OPEN for part in row["parts"]}
        found = [part for row in rows for part in row["parts"] if part not in held]
        for row in rows:
            row["parts"] = []
        return found

    def tidy(self) -> list[str]:
        """Ends what nobody has gone on with, and says which part files go with it."""
        gone = []
        for row in list(self.rows.values()):
            late = self._late(row)
            if row["state"] == "running" and row.get("_busy") == set() and late > QUIET:
                self.end(row, "waiting")  # a copy from another PC, between two of its files or left alone
            elif row["state"] == "waiting" and late > (DAY if row["dir"] == "up" else BROKEN):
                gone += self.cancel(row)
            elif row["state"] == "failed" and late > DAY and row["parts"]:  # refused at the end
                gone += self._left([row])
                self.save_soon()
        return gone

    def _late(self, row: dict) -> float:
        """Seconds since something happened to it. While the clock stands before that moment, those from now on count: it
        was set back, or it is wrong since the start and will jump to the right time when the network tells it."""
        late, mono = self.clock.now() - row["at"], self.clock.mono()
        if late >= 0:
            row.pop("_behind", None)
            return late
        return mono - row.setdefault("_behind", mono)

    # reading and keeping

    def shown(self, chat: list[dict], live: bool = False) -> list[dict]:
        """Newest first. live: only what is under way."""
        own = [
            {key: row[key] for key in PUBLIC if row.get(key) is not None}
            for row in reversed(self.rows.values())
            if not live or row["state"] in OPEN
        ]
        if live:
            return own[:SHOWN]
        theirs = [
            {key: row[key] for key in PUBLIC if row.get(key) is not None}
            for row in chat
            if (row.get("ended") or 0) > self.cleared
        ]
        under_way = [row for row in own if row["state"] in OPEN]
        over = sorted(
            (row for row in own + theirs if row["state"] not in OPEN),
            key=lambda row: row.get("ended") or 0,
            reverse=True,
        )
        return (under_way + over)[:SHOWN]

    def save_soon(self) -> None:
        self._changed = True
        if self._saving is None or self._saving.done():
            self._saving = self._spawn(self._save_later())

    async def _save_later(self) -> None:
        while self._changed:
            await asyncio.sleep(0.5)  # many small files end in one write
            await self.save()

    async def save(self) -> None:
        async with self._writing:
            self._changed = False
            over = [id for id, row in self.rows.items() if row["state"] not in OPEN]
            parts = self._left([self.rows.pop(id) for id in over[: max(0, len(self.rows) - KEPT)]])
            rows = [{key: value for key, value in row.items() if not key.startswith("_")} for row in self.rows.values()]
            await in_thread(self._keep, rows, parts)

    def _keep(self, rows: list[dict], parts: list[str]) -> None:
        for part in parts:  # no row knows them any more
            drop_part(part)
        write_json(self.path, {"rows": rows, "cleared": self.cleared})
