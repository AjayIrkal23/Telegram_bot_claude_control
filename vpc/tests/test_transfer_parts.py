"""A download in several parts at once (contracts 22.6): download managers and some browsers ask for four pieces side by
side. How far it is, and whether it is over, follows from all of them together."""

import asyncio
from pathlib import Path

from test_agent_core_world import eventually, in_world
from test_transfer_breaks import raw
from test_transfer_range import DATA, film

from vpc.agent.areas import files, transfers

AREAS = {"files": files, "transfers": transfers}
PIECE = len(DATA) // 4


async def part(w, url, first, last):
    """Asks for these bytes and reads only the headers -> the connection."""
    head = f"Connection: close\r\nRange: bytes={first}-{last}\r\n"
    line = await raw(w, url, head, method="GET")
    await line[0].readuntil(b"\r\n\r\n")
    return line


async def four(w, url):
    return [await part(w, url, n * PIECE, (n + 1) * PIECE - 1) for n in range(4)]


async def end(w, *lines):
    for _, writer in lines:
        writer.close()
    await eventually(lambda: not w.app.transfers._running)


@in_world(areas=AREAS)
async def test_the_figure_is_what_has_left_and_not_the_last_byte_that_was_asked_for(w):
    answer = await film(w, await w.browser(unlocked=True))
    lines = await four(w, answer["url"])
    await asyncio.sleep(0.3)
    row = w.app.transfers.book.rows[answer["id"]]
    assert row["done"] < 3 * PIECE  # hardly anything has left, and the last part alone would say all of it
    await end(w, *lines)


@in_world(areas=AREAS)
async def test_one_part_that_broke_is_not_done_until_it_has_come(w):
    answer = await film(w, await w.browser(unlocked=True))
    lines = await four(w, answer["url"])
    row = w.app.transfers.book.rows[answer["id"]]
    lines[1][1].close()
    for n in (0, 2, 3):
        assert await lines[n][0].read() == DATA[n * PIECE : (n + 1) * PIECE]
    await end(w, *lines)
    assert row["state"] == "waiting"
    line = await part(w, answer["url"], PIECE, 2 * PIECE - 1)
    assert await line[0].read() == DATA[PIECE : 2 * PIECE]
    await end(w, line)
    assert (row["state"], row["done"]) == ("done", len(DATA))


@in_world(areas=AREAS)
async def test_a_fast_part_does_not_end_the_address_of_a_slow_one(w):
    b = await w.browser(unlocked=True)
    answer = await film(w, b)
    slow = await part(w, answer["url"], 0, len(DATA) - 1)
    fast = await part(w, answer["url"], len(DATA) - 1000, len(DATA) - 1)
    assert await fast[0].read() == DATA[-1000:]
    fast[1].close()
    await eventually(lambda: len(w.app.transfers._running) == 1)
    w.later(1000)  # longer than a broken download keeps its address
    assert (await b.req("files.download", items=[f"{w.dir}/film.mp4"]))["ok"]  # which sweeps out the old addresses
    await end(w, slow)
    again = await part(w, answer["url"], 5_000_000, len(DATA) - 1)
    assert await again[0].read() == DATA[5_000_000:]
    await end(w, again)


@in_world(areas=AREAS)
async def test_a_folder_that_is_gone_says_so(w):
    """And not that the line was cut, which would let him try again for ever."""
    b = await w.browser(unlocked=True)
    folder = Path(w.dir, "docs")
    folder.mkdir()
    (folder / "x").write_bytes(b"x")
    answer = (await b.req("files.download", items=[str(folder)]))["data"]
    (folder / "x").unlink()
    folder.rmdir()
    reader, writer = await raw(w, answer["url"], "Connection: close\r\n", method="GET")
    await reader.read()
    await end(w, (reader, writer))
    row = w.app.transfers.book.rows[answer["id"]]
    assert (row["state"], row["code"]) == ("failed", "gone")
