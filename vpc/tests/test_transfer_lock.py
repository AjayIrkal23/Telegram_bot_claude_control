"""The idle lock in the middle of a queue (contracts 22.6): asking for an address does not put it off, and what has an
address goes on for hours, into a PC and from one to the other. Lock everything ends all of it (test_transfer_sum.py,
test_transfer_copy_refused.py)."""

import asyncio
import os
import sys
from pathlib import Path

import pytest
from test_agent_core_transfer import file_args, put
from test_agent_core_world import eventually, in_world

import chatfiles
from vpc.agent.areas import files, transfers
from vpc.agent.transfer import TOKENS
from vpc.agent.transfersum import Sum

sys.path.insert(0, str(Path(__file__).with_name("data") / "transfer"))
from both import between  # noqa: E402

AREAS = {"files": files, "transfers": transfers}
AHEAD = 3000  # web/src/areas/files/transfers/queue/ahead.ts: so many the page asks for at once


@pytest.fixture(autouse=True)
def book(tmp_path, monkeypatch):
    monkeypatch.setattr(chatfiles, "BOOK", tmp_path / "went.json")


def total(data: bytes) -> str:
    made = Sum()
    made.add(data)
    return made.hex()


async def idle_lock(w, b):
    w.root.unlocked.clear()
    w.root.event("locked", sid=b.ready["sid"], reason="idle")
    await b.kind("locked")


@in_world(areas=AREAS)
async def test_a_queue_of_many_files_goes_on_after_the_idle_lock(w):
    b = await w.browser(unlocked=True)
    names = [f"f{n:03}" for n in range(200)]
    urls = [(await b.req("files.upload", **file_args(w, name, size=3)))["data"]["url"] for name in names]
    await idle_lock(w, b)
    assert (await b.req("files.upload", **file_args(w, "late", size=3)))["code"] == "locked"
    w.later(11 * 3600)
    for url in urls:
        status, said = await put(w, f"{url}?sum={total(b'abc')}", b"abc")
        assert status == 200 and "saved" in said
    assert sorted(name for name in os.listdir(w.dir) if name in names) == names


@in_world(areas=AREAS)
async def test_the_first_address_is_still_good_when_the_page_has_asked_for_all_that_it_asks_for(w):
    """The oldest would go first when there are too many. Two devices ask here, each for as many as a page does."""
    b = await w.browser(unlocked=True)
    first = (await b.req("files.upload", **file_args(w, "first", size=3)))["data"]["url"]
    token = next(iter(w.app.transfers._tokens.values()))
    assert 2 * AHEAD < TOKENS
    for n in range(2 * AHEAD - 1):
        w.app.transfers._tokens[f"other{n}"] = token
    last = (await b.req("files.upload", **file_args(w, "last", size=3)))["data"]["url"]
    for url in (first, last):
        assert (await put(w, url, b"abc"))[0] == 200


@between
async def test_a_copy_to_the_other_pc_goes_on_after_the_idle_lock_of_both(p):
    made = p.make(**{f"film{n}": 3_000_000 for n in range(4)})
    p.line.slow = 0.01
    await p.hand_over(list(made))
    await eventually(lambda: p.row()["done"] > 500_000)
    await asyncio.gather(idle_lock(p.w, p.a), idle_lock(p.g, p.b))
    late = {"dir": str(p.there), "name": "x", "size": 1, "mtime": 1, "overwrite": False}
    assert (await p.b.req("files.upload", **late))["code"] == "locked"
    assert p.row()["files_done"] < 4
    row = await p.over("done", 30)
    assert row["files_done"] == 4 and p.arrived() == made
