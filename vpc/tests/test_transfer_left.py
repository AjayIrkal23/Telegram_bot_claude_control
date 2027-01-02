"""What is left lying: the part file of an upload that was refused at the end, the rest of one whose day a clock that was
set back would never end, a book that lost fields."""

import asyncio
import json
import time
from pathlib import Path
from unittest.mock import patch

from test_agent_core_transfer import DATA, cut_after, file_args, put
from test_agent_core_world import eventually, in_world
from test_transfer_breaks import between, parts, raw

from vpc.agent import transferbook
from vpc.agent.areas import files, transfers
from vpc.agent.config import Clock
from vpc.agent.transferbook import Book
from vpc.common.files import Upload

AREAS = {"files": files, "transfers": transfers}


async def _whole_part_left(w, b):
    """A file of the same name appears while the upload runs: it is refused at the end, and its part stays."""
    answer = (await b.req("files.upload", **file_args(w)))["data"]
    reader, writer = await raw(w, answer["url"], f"X-Offset: 0\r\nContent-Length: {len(DATA)}\r\n", DATA[:1000])
    await eventually(lambda: parts(w.dir))
    Path(w.dir, "a b.bin").write_text("somebody was quicker")
    writer.write(DATA[1000:])
    assert b" 400 " in await reader.readline()
    writer.close()
    assert parts(w.dir) and w.app.transfers.book.rows[answer["id"]]["code"] == "exists"


@in_world(areas=AREAS)
async def test_the_part_of_a_failed_upload_goes_when_the_list_is_cleared(w):
    b = await w.browser(unlocked=True)
    await _whole_part_left(w, b)
    assert (await b.req("transfers.clear"))["ok"]
    await eventually(lambda: not parts(w.dir))
    assert Path(w.dir, "a b.bin").read_text() == "somebody was quicker"


@in_world(areas=AREAS)
async def test_the_part_of_a_failed_upload_goes_after_a_day(w):
    b = await w.browser(unlocked=True)
    await _whole_part_left(w, b)
    w.later(86400 - 100)
    await w.app.transfers.tidy()
    assert parts(w.dir)
    w.later(200)
    await w.app.transfers.tidy()
    assert not parts(w.dir) and Path(w.dir, "a b.bin").read_text() == "somebody was quicker"


@in_world(areas=AREAS)
async def test_a_clock_that_was_set_back_does_not_keep_the_rest_for_ever(w):
    b = await w.browser(unlocked=True)
    answer = (await b.req("files.upload", **file_args(w)))["data"]
    await cut_after(w, answer["url"], 0, DATA[:1000])
    await eventually(lambda: not w.app.transfers._running)
    w.later(-30 * 86400)
    await w.app.transfers.tidy()
    assert parts(w.dir)
    w.later(86400 + 100)
    await w.app.transfers.tidy()
    assert not parts(w.dir) and w.app.transfers.book.rows[answer["id"]]["state"] == "cancelled"


def test_a_clock_that_is_wrong_when_the_pc_starts_deletes_nothing(tmp_path):
    """With an empty battery it stands years back until the PC hears the time from the network."""
    path, shift = tmp_path / "transfers.json", tmp_path / "clock"
    row = {"id": "a", "dir": "up", "name": "x", "state": "waiting", "parts": ["/x.vpc-part"], "started": 1, "done": 1}
    path.write_text(json.dumps({"rows": [row | {"at": time.time() - 3600}]}))
    shift.write_text(str(-3 * 365 * 86400))
    book = Book(Clock(str(shift)), str(path), lambda work: work.close())
    assert book.rows and book.tidy() == []
    shift.write_text("0")
    assert book.tidy() == [] and book.rows["a"]["state"] == "waiting"


def test_a_book_that_lost_fields_does_not_keep_the_agent_from_starting(tmp_path):
    path = tmp_path / "transfers.json"
    whole = {"id": "z", "dir": "up", "name": "x", "state": "waiting", "parts": [], "started": 1, "done": 1, "at": 5}
    odd = [whole | {"id": ["x"]}, whole | {"parts": 7}, whole | {"at": "x"}, whole | {"name": None}]
    for kept in ({"rows": [{"id": "a"}, {"id": "b", "dir": "up"}, 7]}, {"rows": 5}, [1], {"rows": odd, "cleared": "x"}):
        path.write_text(json.dumps(kept))
        book = Book(Clock(), str(path), None)
        assert book.shown([{"id": "c", "state": "done", "ended": 5}]) == [{"id": "c", "state": "done", "ended": 5}], kept
        assert book.tidy() == []


@in_world(areas=AREAS)
async def test_an_error_that_nobody_thought_of_ends_the_row(w):
    """Else the list says for ever that it runs."""
    b = await w.browser(unlocked=True)
    answer = (await b.req("files.upload", **file_args(w)))["data"]
    with patch.object(w.app.transfers.book, "move", side_effect=RuntimeError("inside")):
        assert (await put(w, answer["url"], DATA))[0] == 400
    assert w.app.transfers.book.rows[answer["id"]]["state"] == "failed"


# parts that nobody would ever have taken away, and one that was taken from under a copy


@in_world(areas=AREAS)
async def test_a_row_that_leaves_the_full_book_takes_its_part_along(w):
    b = await w.browser(unlocked=True)
    await _whole_part_left(w, b)
    book = w.app.transfers.book
    for n in range(300):
        book.end(book.begin(f"{n:012x}", "up", f"f{n}", "/d", 1), "done")
    await book.save()
    assert len(book.rows) == 200 and not parts(w.dir)


@in_world(areas=AREAS)
async def test_an_older_state_of_the_book_does_not_replace_a_newer_one(w):
    """The agent ends, and writes the book while an older state of it is still on its way to a slow disk."""
    book, real, writing = w.app.transfers.book, transferbook.write_json, []

    def slow(path, data):
        writing.append(True)
        if len(writing) == 1:
            time.sleep(0.4)
        real(path, data)

    transferbook.write_json = slow
    try:
        row = book.begin("a" * 12, "up", "x", "/d", 1)
        first = asyncio.ensure_future(book.save())
        await eventually(lambda: writing)
        row["state"] = "done"
        await book.save()
        await first
    finally:
        transferbook.write_json = real
    assert json.loads(Path(w.dir, "transfers.json").read_text())["rows"][0]["state"] == "done"


@in_world(areas=AREAS)
async def test_a_browser_that_goes_before_the_first_byte_leaves_no_empty_file(w):
    b = await w.browser(unlocked=True)
    answer = (await b.req("files.upload", **file_args(w)))["data"]
    real, opened = Upload.__init__, []

    def slow(part, *args):
        real(part, *args)
        opened.append(True)
        time.sleep(0.3)

    Upload.__init__ = slow
    try:
        _, writer = await raw(w, answer["url"], f"X-Offset: 0\r\nContent-Length: {len(DATA)}\r\n")
        await eventually(lambda: opened)
        writer.close()
        await eventually(lambda: not w.app.transfers._running)
    finally:
        Upload.__init__ = real
    assert not parts(w.dir)


@between
async def test_the_old_row_of_a_copy_does_not_take_the_part_of_the_new_one(p):
    """He pauses a copy and goes on with it: that is a second row on the other PC, and the first one waits there still.
    He stops that, or its day ends, while the second one writes the same file."""
    made = p.make(film=6_000_000)
    p.line.slow = 0.03
    await p.hand_over(["film"], copy="a" * 12)
    await eventually(lambda: p.row()["done"] > 1_000_000)
    assert (await p.a.req("transfers.cancel", id="a" * 12))["ok"]
    await eventually(lambda: not p.g.app.transfers._running)
    await p.hand_over(["film"], copy="b" * 12)
    await eventually(lambda: p.row(p.g)["id"] == "b" * 12 and p.row(p.g)["done"] > 1_500_000)
    assert (await p.b.req("transfers.cancel", id="a" * 12))["ok"]
    assert parts(p.there)
    await p.over("done", 30)
    assert p.arrived() == made


@between
async def test_a_file_of_a_stopped_copy_that_comes_late_leaves_nothing(p):
    p.g.app.transfers.copied.stopped.add("b" * 12)
    about = {"params": {"copy": "b" * 12, "from": "mercy", "of": "4", "all": "3"}, "headers": {"X-Offset": "0"}}
    async with p.g.http.put(f"http://agent/up/{await p.address('late', 3)}", data=b"abc", **about) as answer:
        assert answer.status == 400
    assert not list(p.there.iterdir())
