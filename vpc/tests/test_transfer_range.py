"""A download that broke off goes on (contracts 22.6): Range, until the file is through; how long its address lives."""

import asyncio
import os
from unittest.mock import patch

from test_agent_core_transfer import get
from test_agent_core_world import eventually, in_world
from test_transfer_sum import total

from vpc.agent.areas import files, transfers
from vpc.agent.transferdown import READ

AREAS = {"files": files, "transfers": transfers}
DATA = os.urandom(20_000_000)  # more than what lies in the pipes on the way


async def ask(w, url, **headers):
    async with w.http.get(
        f"http://agent{url}", headers={name.replace("_", "-"): value for name, value in headers.items()}
    ) as answer:
        return answer.status, answer.headers, await answer.read()


async def film(w, b, data=DATA):
    with open(f"{w.dir}/film.mp4", "wb") as file:
        file.write(data)
    return (await b.req("files.download", items=[f"{w.dir}/film.mp4"]))["data"]


async def begin_and_break(w, url, bytes_=5_000_000):
    """A browser that loses its line after a while -> what it has, with the headers in front."""
    reader, writer = await asyncio.open_unix_connection(f"{w.dir}/agent.sock")
    writer.write(f"GET {url} HTTP/1.1\r\nHost: agent\r\n\r\n".encode())
    got = b""
    while len(got) < bytes_:
        got += await reader.read(65536)
    writer.close()
    await eventually(lambda: not w.app.transfers._running)
    return got.split(b"\r\n\r\n", 1)[1]


@in_world(areas=AREAS)
async def test_a_broken_download_goes_on_at_its_byte(w):
    b = await w.browser(unlocked=True)
    answer = await film(w, b)
    have = await begin_and_break(w, answer["url"])
    row = w.app.transfers.book.rows[answer["id"]]
    assert row["state"] == "waiting"
    assert len(have) - READ <= row["done"] < len(DATA)  # it counts a piece when all of it has left
    w.later(600)  # he was in a tunnel for ten minutes
    status, headers, rest = await ask(w, answer["url"], Range=f"bytes={len(have)}-")
    assert status == 206 and have + rest == DATA
    assert headers["Content-Range"] == f"bytes {len(have)}-{len(DATA) - 1}/{len(DATA)}" and headers[
        "Content-Length"
    ] == str(len(rest))
    assert (row["state"], row["done"]) == ("done", len(DATA)) and row is w.app.transfers.book.rows[answer["id"]]
    # through: nobody begins again from 0, but the last bytes may have been lost on the way
    assert (await get(w, answer["url"]))[0] == 404 and (await ask(w, answer["url"], Range="bytes=0-"))[0] == 404
    status, _, last = await ask(w, answer["url"], Range=f"bytes={len(DATA) - 10}-")
    assert status == 206 and last == DATA[-10:]
    w.later(901)
    assert (await ask(w, answer["url"], Range=f"bytes={len(DATA) - 10}-"))[0] == 404


@in_world(areas=AREAS)
async def test_a_file_that_changed_meanwhile_begins_anew_and_is_never_joined(w):
    b = await w.browser(unlocked=True)
    answer = await film(w, b)
    _, headers, first = await ask(w, answer["url"], Range="bytes=0-99")
    assert first == DATA[:100] and headers["Accept-Ranges"] == "bytes"
    assert (await ask(w, answer["url"], Range="bytes=100-199", If_Range=headers["ETag"]))[2] == DATA[100:200]
    status, _, whole = await ask(w, answer["url"], Range="bytes=100-199", If_Range='"another"')
    assert status == 200 and whole == DATA
    answer = await film(w, b)
    await begin_and_break(w, answer["url"])
    other = os.urandom(len(DATA))
    await film(w, b, other)
    status, _, whole = await ask(w, answer["url"], Range="bytes=1000-")  # a client that does not ask with If-Range
    assert status == 200 and whole == other


@in_world(areas=AREAS)
async def test_every_lock_ends_an_address_that_waits(w):
    for reason in ("idle", "lock_all", "revoked"):
        b = await w.browser(unlocked=True)
        answer = await film(w, b)
        await begin_and_break(w, answer["url"])
        if reason == "lock_all":
            w.root.event("lock_all")
        else:
            w.root.event("locked", sid=b.ready["sid"], reason=reason)
        await eventually(lambda: not w.app.transfers._tokens)
        assert (await ask(w, answer["url"], Range="bytes=100-"))[0] == 404, reason


@in_world(areas=AREAS)
async def test_ranges_that_make_no_sense_and_too_many_at_once(w):
    b = await w.browser(unlocked=True)
    answer = await film(w, b)
    with patch.object(w.app.log, "error") as fault:
        status, headers, _ = await ask(w, answer["url"], Range=f"bytes={len(DATA)}-")
        assert status == 416 and headers["Content-Range"] == f"bytes */{len(DATA)}"
        fault.assert_not_called()  # an answer to a browser, and nothing that is broken here
    for odd in ("bytes=5-3,9-", "bytes=-5", "lines=1-2", "bytes=x-"):
        answer = await film(w, b, b"0123456789")
        assert (await ask(w, answer["url"], Range=odd))[2] == b"0123456789", odd  # as if there were no Range
    answer = await film(w, b)
    lines = []
    for _ in range(4):
        reader, writer = await asyncio.open_unix_connection(f"{w.dir}/agent.sock")
        writer.write(f"GET {answer['url']} HTTP/1.1\r\nHost: agent\r\nRange: bytes=5-\r\n\r\n".encode())
        await reader.read(100)
        lines.append(writer)
    assert (await ask(w, answer["url"], Range="bytes=5-"))[0] == 404
    for writer in lines:
        writer.close()


@in_world(areas=AREAS)
async def test_an_empty_file_and_one_that_is_gone(w):
    b = await w.browser(unlocked=True)
    answer = await film(w, b, b"")
    assert (await ask(w, answer["url"]))[2] == b"" and w.app.transfers.book.rows[answer["id"]]["state"] == "done"
    answer = await film(w, b)
    os.unlink(f"{w.dir}/film.mp4")
    assert (await ask(w, answer["url"]))[0] == 404
    answer = await film(w, b)
    os.unlink(f"{w.dir}/film.mp4")
    os.symlink("/etc/hostname", f"{w.dir}/film.mp4")  # something else took its place
    assert (await ask(w, answer["url"]))[0] == 404


@in_world(areas=AREAS)
async def test_the_page_can_compare_what_it_has_fetched(w):
    b = await w.browser(unlocked=True)
    answer = await film(w, b)
    _, headers, body = await ask(w, f"{answer['url']}?sum=1")
    assert body == DATA and headers["X-Sum"] == total(DATA) and headers["Access-Control-Expose-Headers"] == "X-Sum"


@in_world(areas=AREAS)
async def test_a_stopped_download_does_not_go_on(w):
    b = await w.browser(unlocked=True)
    answer = await film(w, b)
    reader, writer = await asyncio.open_unix_connection(f"{w.dir}/agent.sock")
    writer.write(f"GET {answer['url']} HTTP/1.1\r\nHost: agent\r\n\r\n".encode())
    await reader.read(1000)
    assert (await b.req("transfers.cancel", id=answer["id"]))["ok"]
    assert w.app.transfers.book.rows[answer["id"]]["state"] == "cancelled" and not w.app.transfers._running
    assert (await ask(w, answer["url"], Range="bytes=100-"))[0] == 404
    writer.close()
