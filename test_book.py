"""The book (contracts 26.3): each request once, on the disk before the answer, and what a stop broke off is told until Telegram has it."""
import asyncio
import sqlite3
import stat
import subprocess
import sys
import threading
from pathlib import Path

import pytest

import book as books
import panel
import tasks
from book import Book


class Clock:
    def __init__(self, now=1_000_000.0):
        self.now = now

    def __call__(self):
        return self.now


def test_an_update_is_begun_once_and_ended(tmp_path):
    book = Book(tmp_path / "state" / "book.sqlite")
    assert book.begin(5, "Stop a session", 1) is True and book.known(5)
    assert book.begin(5, "Stop a session", 1) is False
    book.end(5)
    assert book.begin(5, None, 1) is False and book.broken() == [] and not book.known(6)
    assert stat.S_IMODE((tmp_path / "state" / "book.sqlite").stat().st_mode) == 0o600


def test_what_begin_has_answered_is_on_the_disk_when_the_process_is_killed(tmp_path):
    """The process is killed the moment `begin` has returned: the row is there for the next one."""
    code = ("import os, signal, sys\nfrom book import Book\nbook = Book(sys.argv[1])\nbook.begin(7, 'Stop a session', 1)\n"
            "book.confirming(8, 'Lock', 1)\nos.kill(os.getpid(), signal.SIGKILL)\n")
    done = subprocess.run([sys.executable, "-c", code, str(tmp_path / "book.sqlite")], cwd=Path(__file__).parent)
    assert done.returncode == -9
    book = Book(tmp_path / "book.sqlite")
    assert book.broken() == [(7, "Stop a session", 1)] and book.doubtful() == [(8, "Lock", 1)]
    assert book.begin(7, "Stop a session", 1) is False and book.confirming(8, "Lock", 1) is False      # never begun later


def test_a_broken_row_is_named_until_telegram_has_taken_the_message(tmp_path):
    book = Book(tmp_path / "book.sqlite")
    book.begin(1, "Stop a session", 1)
    book.begin(2, None, 1)                                    # a page that only looks: nothing to say about it
    assert book.broken() == [(1, "Stop a session", 1)] == book.broken()      # naming marks nothing
    book.told(1)
    assert book.broken() == [] and book.begin(1, None, 1) is False


def test_a_request_of_nobody_is_doubtful_until_telegram_has_answered(tmp_path):
    book = Book(tmp_path / "book.sqlite")
    assert book.confirming(1, "Lock", 1) is True and book.confirming(1, "Lock", 1) is False
    assert book.doubtful() == [(1, "Lock", 1)] and book.broken() == []
    book.confirmed(1)
    assert book.doubtful() == [] and book.broken() == [(1, "Lock", 1)]


def test_the_newest_5000_rows_are_kept_and_a_row_of_two_days_ago_does_not_count(tmp_path):
    clock = Clock()
    book = Book(tmp_path / "book.sqlite", clock=clock)
    for i in range(5010):
        clock.now += 1
        book.begin(i, None, 1)
    assert not book.known(9) and book.known(10) and book.known(5009)
    book.begin(9000, "Stop a session", 1)
    clock.now += 48 * 3600 + 1
    assert not book.known(9000) and book.broken() == [(9000, "Stop a session", 1)]       # it is told all the same
    assert book.begin(9000, "Lock", 1) is True      # Telegram starts anew with other numbers after a quiet week


def test_a_clock_that_was_set_back_does_not_throw_out_what_was_just_begun(tmp_path, monkeypatch):
    """Else the row is gone the moment it is written, and a request that Telegram hands over again is done twice."""
    monkeypatch.setattr(books, "ROWS", 3)
    clock = Clock()
    book = Book(tmp_path / "book.sqlite", clock=clock)
    for ident in (1, 2, 3):
        book.begin(ident, None, 1)
    clock.now -= 3600
    assert book.begin(4, "Stop a session", 1) and not book.begin(4, "Stop a session", 1)
    assert [row[0] for row in book.broken()] == [4]


def test_two_threads_that_begin_the_same_id_get_one_true(tmp_path):
    book, got, gate = Book(tmp_path / "book.sqlite"), [], threading.Barrier(8)

    def begin():
        gate.wait()
        got.append(book.begin(3, "Lock", 1))

    threads = [threading.Thread(target=begin) for _ in range(8)]
    for thread in threads:
        thread.start()
    for thread in threads:
        thread.join()
    assert sorted(got) == [False] * 7 + [True]


def test_notes_outlive_the_book(tmp_path):
    book = Book(tmp_path / "book.sqlite")
    assert book.note("listened") is None
    assert book.note("listened", "12") == "12"
    assert Book(tmp_path / "book.sqlite").note("listened") == "12"


def test_a_damaged_book_is_set_aside_and_a_new_one_begun(tmp_path, caplog):
    (tmp_path / "book.sqlite").write_bytes(b"this is no database at all " * 200)
    book = Book(tmp_path / "book.sqlite")
    assert book.begin(1, "Lock", 1) is True and book.known(1)
    assert [p.name for p in tmp_path.glob("book.sqlite.broken-*")] and "set aside" in caplog.text


def test_a_book_that_cannot_be_written_does_not_keep_the_bot_silent(tmp_path, monkeypatch, caplog):
    """A full disk: the new file cannot be written either, so the book goes on in memory."""
    book, connect = Book(tmp_path / "book.sqlite"), books._connect

    def full(*_):
        raise sqlite3.OperationalError("database or disk is full")

    class Full:
        execute, close = full, lambda self: None

    monkeypatch.setattr(books, "_connect", lambda path: connect(path) if path == ":memory:" else full())
    book.db = Full()
    assert book.begin(2, "Lock", 1) is True and "memory" in caplog.text
    assert book.begin(2, "Lock", 1) is False


def fill_up(book, folder):
    """The book takes no more pages than it has now: requests come until it is set aside."""
    book.db.execute(f"PRAGMA max_page_count={book.db.execute('PRAGMA page_count').fetchone()[0]}")
    ident = 10
    while not list(folder.glob("book.sqlite.broken-*")) and ident < 3000:
        book.begin(ident, "x" * 400, 1)
        book.end(ident)
        ident += 1
    return book


def spoil_an_index(book, folder):
    """A bad block in an index: the rows can still be read, every write fails."""
    page = book.db.execute("SELECT rootpage FROM sqlite_master WHERE name='seen_at'").fetchone()[0]
    size = book.db.execute("PRAGMA page_size").fetchone()[0]
    book.db.close()
    with open(folder / "book.sqlite", "r+b") as file:
        file.seek((page - 1) * size)
        file.write(b"\xff" * size)
    book = Book(folder / "book.sqlite")
    assert book.begin(3, None, 1)
    return book


def no_new_file(book, folder, monkeypatch):
    """A disk that takes no new book: it is held in memory."""
    connect = books._connect

    def only_memory(path):
        if path != ":memory:":
            raise sqlite3.OperationalError("database or disk is full")
        return connect(path)

    monkeypatch.setattr(books, "_connect", only_memory)
    book.db.execute("PRAGMA query_only=ON")        # the next write fails as on a full disk
    assert book.begin(3, None, 1)
    return book


@pytest.mark.parametrize("trouble", ["full", "damaged", "no new file"])
def test_a_book_that_is_set_aside_hands_its_rows_and_notes_on(tmp_path, monkeypatch, trouble):
    """A note keeps a removed PC away and the rows say what a stop broke off: neither may stay behind in the old file."""
    book = Book(tmp_path / "book.sqlite")
    book.begin(1, "Stop a session", 1)
    book.confirming(2, "Lock", 1)
    book.note("off", "123")
    if trouble == "full":
        book = fill_up(book, tmp_path)
    elif trouble == "damaged":
        book = spoil_an_index(book, tmp_path)
    else:
        book = no_new_file(book, tmp_path, monkeypatch)
    assert list(tmp_path.glob("book.sqlite.broken-*"))
    assert book.broken() == [(1, "Stop a session", 1)] and book.doubtful() == [(2, "Lock", 1)] and book.note("off") == "123"
    assert book.begin(1, None, 1) is False and book.begin(4000, None, 1) is True
    assert book.db.execute("PRAGMA integrity_check").fetchone() == ("ok",)       # no damaged page has come along


def test_a_job_that_counts_holds_the_row_of_its_update_open():
    async def run():
        counted: list = []
        token = tasks.COUNTING.set(counted)
        try:
            gate = asyncio.Event()
            tasks.background(gate.wait(), counts=True)
            tasks.background(asyncio.sleep(0))               # nothing waits for it, as before
            panel.background(asyncio.sleep(0))
        finally:
            tasks.COUNTING.reset(token)
        assert len(counted) == 1 and not counted[0].done()
        gate.set()
        await asyncio.gather(*counted, *panel.TASKS)
        tasks.background(asyncio.sleep(0), counts=True)      # outside an update: nothing to hold
        await asyncio.gather(*panel.TASKS)

    asyncio.run(run())
