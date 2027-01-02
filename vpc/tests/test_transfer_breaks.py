"""What breaks in the middle: a lock under a read, a line that fails after a long while, a browser that goes while its
file is being saved or before the first byte. What is left lying afterwards: test_transfer_left.py."""

import asyncio
import os
import sys
import time
from pathlib import Path

from aiohttp import web
from test_agent_core_transfer import DATA, file_args
from test_agent_core_world import World, eventually, in_world

from vpc.agent.areas import files, transfers
from vpc.agent.transferdown import READ
from vpc.common.files import Upload

sys.path.insert(0, str(Path(__file__).with_name("data") / "transfer"))
from both import between  # noqa: E402

AREAS = {"files": files, "transfers": transfers}


def parts(folder):
    return [name for name in os.listdir(folder) if name.endswith(".vpc-part")]


def held(path):
    """How many descriptors of this program are open on `path`."""
    found = 0
    for number in os.listdir("/proc/self/fd"):
        try:
            found += os.readlink(f"/proc/self/fd/{number}") == str(path)
        except OSError:
            pass
    return found


async def raw(w, url, head="", body=b"", method="PUT"):
    """A browser on its own connection, which can hang up whenever it likes."""
    reader, writer = await asyncio.open_unix_connection(f"{w.dir}/agent.sock")
    writer.write(f"{method} {url} HTTP/1.1\r\nHost: agent\r\n{head}\r\n".encode() + body)
    await writer.drain()
    return reader, writer


# from one PC to the other


@between
async def test_a_file_is_not_closed_under_a_read_that_still_goes_on(p):
    """Else the thread reads whatever file got that number next, and it would go to the other PC."""
    p.make(film=8_000_000)
    p.line.slow = 0.01
    real, bad, reading = os.pread, [], []

    def slow(fd, count, at):
        if count == READ and at > 1_000_000:
            reading.append(at)
            time.sleep(0.4)
        try:
            return real(fd, count, at)
        except OSError as error:
            bad.append(error)
            raise

    os.pread = slow
    try:
        await p.hand_over(["film"])
        await eventually(lambda: reading)
        p.w.root.event("lock_all")
        await p.over("cancelled")
        await asyncio.sleep(0.8)
    finally:
        os.pread = real
    assert not bad


@between
async def test_a_line_that_breaks_after_a_long_while_of_sending_is_tried_again(p):
    """A large file over a slow line takes hours. Ten minutes without an answer are not ten minutes without progress."""
    made = p.make(film=24_000_000)
    p.line.slow = 0.001
    p.line.breaks = [None, 20_000_000]  # the first request only asks how much is there
    p.line.after = (4_000_000, lambda: p.w.later(700))
    await p.hand_over(["film"])
    await p.over("done", 40)
    assert p.arrived() == made


@between
async def test_a_copy_whose_stop_got_lost_sends_nothing_more(p):
    """Python 3.10's wait_for can swallow a cancellation that meets its result."""
    p.make(a=10, b=10)
    await p.hand_over(["a"], of="2", copy="e" * 12)
    await eventually(lambda: p.row()["files_done"] == 1)
    copy = p.w.app.transfers.copies.all["e" * 12]
    copy._end("cancelled")
    copy.add(1, [str(p.here / "b")], [await p.address("b", 10)])
    await asyncio.sleep(0.5)
    assert "b" not in p.arrived()


@between
async def test_a_file_that_may_not_be_read_says_so(p):
    p.make(secret=10, good=10)
    up = [await p.address(name, 10) for name in ("secret", "good")]
    os.chmod(p.here / "secret", 0)
    assert (await p.hand_over(["secret", "good"], up=up, size=20))[0] == 200
    assert (await p.over("failed"))["left"] == [[0, "permission"]]


# into this PC


@in_world(areas=AREAS)
async def test_a_file_that_is_saved_while_the_line_breaks_says_done(w):
    """Writing a large file onto the disk takes seconds. The phone may give up in them; the file is there all the same."""
    b = await w.browser(unlocked=True)
    answer = (await b.req("files.upload", **file_args(w, size=3)))["data"]
    real, saving = Upload.finish, []

    def slow(part):
        saving.append(True)
        time.sleep(0.4)
        return real(part)

    Upload.finish = slow
    try:
        _, writer = await raw(w, answer["url"], "X-Offset: 0\r\nContent-Length: 3\r\n", b"abc")
        await eventually(lambda: saving)
        writer.close()
        await eventually(lambda: not w.app.transfers._running)
    finally:
        Upload.finish = real
    assert Path(w.dir, "a b.bin").read_bytes() == b"abc"
    assert w.app.transfers.book.rows[answer["id"]]["state"] == "done"
    await eventually(lambda: w.root.lines())
    assert w.root.lines()[0]["detail"]["act"] == "files.upload"


# out of this PC


def _gone_before_the_first_byte(monkeypatch):
    real, left = web.StreamResponse.prepare, [True]

    async def prepare(response, request):
        if left and request.path.startswith("/dl/"):
            left.pop()
            raise ConnectionResetError("the browser has gone")
        return await real(response, request)

    monkeypatch.setattr(web.StreamResponse, "prepare", prepare)


def test_a_download_whose_browser_is_gone_before_the_first_byte_is_not_left_running(monkeypatch):
    async def run():
        async with World(areas=AREAS) as w:
            b = await w.browser(unlocked=True)
            Path(w.dir, "docs").mkdir()
            Path(w.dir, "docs", "x").write_bytes(DATA)
            for items, state in (([f"{w.dir}/docs/x"], "waiting"), ([f"{w.dir}/docs"], "failed")):
                answer = (await b.req("files.download", items=items))["data"]
                _gone_before_the_first_byte(monkeypatch)
                _, writer = await raw(w, answer["url"], method="GET")
                await eventually(lambda id=answer["id"]: id in w.app.transfers.book.rows)
                await eventually(lambda: not w.app.transfers._running)
                writer.close()
                assert w.app.transfers.book.rows[answer["id"]]["state"] == state

    asyncio.run(run())


def test_a_download_of_root_that_never_began_lets_go_of_vpc_root(monkeypatch):
    async def run():
        async with World(areas=AREAS) as w:
            b = await w.browser(unlocked=True)
            over = asyncio.Event()

            async def carry(message, reader, writer):
                await reader.read()  # until the agent hangs up
                over.set()

            w.root.answers["stream"], w.root.streams["stream"] = {"size": 6}, carry
            w.root.acts["rfiles.download"] = {"result": {"token": "R", "name": "shadow"}}
            url = (await b.signed("rfiles.download", items=["/etc/shadow"]))["data"]["url"]
            _gone_before_the_first_byte(monkeypatch)
            _, writer = await raw(w, url, method="GET")
            await asyncio.wait_for(over.wait(), 3)
            writer.close()

    asyncio.run(run())


@in_world(areas=AREAS)
async def test_a_browser_that_loads_in_four_parts_ends_as_done(w):
    b = await w.browser(unlocked=True)
    data = os.urandom(20_000_000)
    Path(w.dir, "film.mp4").write_bytes(data)
    answer = (await b.req("files.download", items=[f"{w.dir}/film.mp4"]))["data"]
    quarter, lines = len(data) // 4, []
    for n in range(4):
        head = f"Connection: close\r\nRange: bytes={n * quarter}-{(n + 1) * quarter - 1}\r\n"
        lines.append(await raw(w, answer["url"], head, method="GET"))
        await lines[n][0].readuntil(b"\r\n\r\n")
    got = []
    for n, (reader, writer) in enumerate(lines):
        got.append(await reader.read())
        writer.close()
        await eventually(lambda n=n: len(w.app.transfers._running) == 3 - n)
        assert w.app.transfers.book.rows[answer["id"]]["state"] == ("done" if n == 3 else "running"), n
    assert b"".join(got) == data


@in_world(areas=AREAS)
async def test_a_browser_that_goes_while_the_file_is_opened_leaves_nothing_open(w):
    b = await w.browser(unlocked=True)
    Path(w.dir, "film.mp4").write_bytes(b"x" * 100)
    answer = (await b.req("files.download", items=[f"{w.dir}/film.mp4"]))["data"]
    real, opening = os.open, []

    def slow(path, flags, *args, **kwargs):
        fd = real(path, flags, *args, **kwargs)
        if str(path).endswith("film.mp4"):
            opening.append(fd)
            time.sleep(0.4)
        return fd

    os.open = slow
    try:
        _, writer = await raw(w, answer["url"], method="GET")
        await eventually(lambda: opening)
        writer.close()
        await eventually(lambda: not w.app.transfers._running)
    finally:
        os.open = real
    assert held(Path(w.dir, "film.mp4")) == 0
