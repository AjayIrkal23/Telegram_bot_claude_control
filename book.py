"""The book of one PC: each update of Telegram is written down before anything is done with it, so each request is done once (contracts 26.3).

A row is `confirming` (nobody's request that changes something, until Telegram has answered), `begun`, `ended` or `told`.
"""
from __future__ import annotations

import logging
import os
import sqlite3
import threading
import time
from contextlib import closing
from pathlib import Path

log = logging.getLogger("claude-rc-bot")
ROWS = 5000             # the newest are kept
FRESH = 48 * 3600       # an older row does not count for `begin`: Telegram starts anew with other numbers after a quiet week
BOOK: "Book | None" = None      # the book of this bot, opened by bot.main


def _connect(path: str) -> sqlite3.Connection:
    """A connection with its tables. `synchronous=FULL`: what `begin` has answered is on the disk."""
    if path != ":memory:":
        Path(path).parent.mkdir(mode=0o700, parents=True, exist_ok=True)
        os.close(os.open(path, os.O_CREAT | os.O_RDWR, 0o600))      # sqlite gives its other files the same rights
    db = sqlite3.connect(path, timeout=5, check_same_thread=False, isolation_level=None)
    try:
        db.execute("PRAGMA journal_mode=WAL")
        db.execute("PRAGMA synchronous=FULL")
        db.execute("CREATE TABLE IF NOT EXISTS seen(id INTEGER PRIMARY KEY, at INTEGER, state TEXT, what TEXT, chat INTEGER)")
        db.execute("CREATE TABLE IF NOT EXISTS note(key TEXT PRIMARY KEY, value TEXT)")
        db.execute("CREATE INDEX IF NOT EXISTS seen_at ON seen(at, id)")
    except sqlite3.Error:
        db.close()
        raise
    return db


class Book:
    def __init__(self, path: Path | str, clock=time.time):
        self.path, self.clock, self.lock = str(path), clock, threading.Lock()
        try:
            self.db = _connect(self.path)
        except (sqlite3.Error, OSError) as e:
            self._set_aside(e)

    def _set_aside(self, error: Exception) -> None:
        """A damaged or full book must not keep the bot silent: it is kept under another name and a new one is begun, with what can still be
        read of the old one."""
        aside = f"{self.path}.broken-{int(time.time())}"
        log.error("the book of requests cannot be used (%s): it is set aside as %s", error, aside)
        try:
            for end in ("", "-wal", "-shm"):
                if os.path.exists(self.path + end):
                    os.replace(self.path + end, aside + end)
            self.db = _connect(self.path)
        except (sqlite3.Error, OSError) as e:
            log.error("no new book can be written (%s): it is held in memory, and what a stop breaks off is not told after it", e)
            self.db = _connect(":memory:")
        self._carry(aside if os.path.exists(aside) else self.path)

    def _carry(self, old: str) -> None:
        """Notes and rows of `old` into the new book, value by value. A copy of its pages (`backup`) would bring a damaged one along, and the
        new book would be set aside with every request."""
        if not os.path.exists(old):
            return
        for table, marks in (("note", "?,?"), ("seen", "?,?,?,?,?")):
            try:
                with closing(sqlite3.connect(old, timeout=5)) as db:
                    rows = db.execute(f"SELECT * FROM {table}").fetchall()
                self.db.execute("BEGIN")
                self.db.executemany(f"INSERT OR IGNORE INTO {table} VALUES({marks})", rows)
                self.db.execute("COMMIT")
            except sqlite3.Error as e:
                log.error("`%s` of the old book did not come along: %s", table, e)
                if self.db.in_transaction:
                    self.db.execute("ROLLBACK")

    def _run(self, work):
        """`work(db)` as one transaction. A second process that holds the file is waited for, never taken for damage."""
        with self.lock:
            for last in (False, True):
                try:
                    self.db.execute("BEGIN IMMEDIATE")
                    result = work(self.db)
                    self.db.execute("COMMIT")
                    return result
                except sqlite3.DatabaseError as e:
                    try:
                        self.db.execute("ROLLBACK")
                    except sqlite3.Error:
                        pass
                    if last or "locked" in str(e):
                        raise
                    self.db.close()
                    self._set_aside(e)

    def _new(self, update_id: int, state: str, what: str | None, chat: int | None) -> bool:
        def work(db):
            now = int(self.clock())
            if db.execute("SELECT 1 FROM seen WHERE id=? AND at>?", (update_id, now - FRESH)).fetchone():
                return False
            db.execute("INSERT OR REPLACE INTO seen VALUES(?,?,?,?,?)", (update_id, now, state, what, chat))
            # never the row just written: after a clock that was set back it looks like the oldest
            db.execute("DELETE FROM seen WHERE id IN (SELECT id FROM seen WHERE id!=? ORDER BY at DESC, id DESC LIMIT -1 OFFSET ?)",
                       (update_id, ROWS - 1))
            return True

        return self._run(work)

    def _set(self, update_id: int, state: str, was: str | None = None) -> None:
        more, args = (" AND state=?", (was,)) if was else ("", ())
        self._run(lambda db: db.execute(f"UPDATE seen SET state=? WHERE id=?{more}", (state, update_id, *args)))

    def _rows(self, state: str) -> list[tuple]:
        return self._run(lambda db: db.execute("SELECT id, what, chat FROM seen WHERE state=? ORDER BY at, id", (state,)).fetchall())

    def known(self, update_id: int) -> bool:
        sql = "SELECT 1 FROM seen WHERE id=? AND at>?"
        return self._run(lambda db: db.execute(sql, (update_id, int(self.clock()) - FRESH)).fetchone()) is not None

    def begin(self, update_id: int, what: str | None, chat: int | None) -> bool:
        """True once for an update, and on the disk when it returns. False: known, nothing is to be done."""
        return self._new(update_id, "begun", what, chat)

    def end(self, update_id: int) -> None:
        self._set(update_id, "ended")

    def confirming(self, update_id: int, what: str, chat: int | None) -> bool:
        return self._new(update_id, "confirming", what, chat)

    def confirmed(self, update_id: int) -> None:
        self._set(update_id, "begun", was="confirming")

    def doubtful(self) -> list[tuple[int, str, int]]:
        return self._rows("confirming")

    def broken(self) -> list[tuple[int, str, int]]:
        """What was begun, has words and has not ended. Marks nothing: `told` does, when Telegram has the message."""
        return [row for row in self._rows("begun") if row[1]]

    def told(self, update_id: int) -> None:
        self._set(update_id, "told")

    def note(self, key: str, value: str | None = None) -> str | None:
        if value is None:
            row = self._run(lambda db: db.execute("SELECT value FROM note WHERE key=?", (key,)).fetchone())
            return row[0] if row else None
        self._run(lambda db: db.execute("INSERT OR REPLACE INTO note VALUES(?,?)", (key, value)))
        return value
