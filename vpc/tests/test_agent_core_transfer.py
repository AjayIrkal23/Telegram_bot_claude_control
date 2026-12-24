"""Files over HTTP: downloads once and whole, uploads that go on after a cut, transfers that a lock cuts."""
import asyncio
import hashlib
import io
import os
import zipfile

import aiohttp
from test_agent_core_world import World, eventually, in_world

from vpc.common import files

DATA = os.urandom(3_000_000)


async def upload(ctx, args):
    return await ctx.transfer.upload(args["dir"], args["name"], args["size"], args["mtime"], args["overwrite"])


async def download(ctx, args):
    path = args["items"][0]
    if os.path.isdir(path):
        async def zipped(write):
            await asyncio.to_thread(files.zip_to, write, args["items"])
        name = os.path.basename(path) + ".zip"
        return {"url": ctx.transfer.download(name, zipped), "name": name}
    size = os.path.getsize(path)

    async def plain(write):
        with open(path, "rb") as file:
            while data := file.read(100_000):
                await write(data)
    name = os.path.basename(path)
    return {"url": ctx.transfer.download(name, plain, size), "name": name}


AREA = {"files": {"HANDLERS": {"files.upload": upload, "files.download": download}}}


async def put(w, url, data, offset="0", **options):
    async with w.http.put(f"http://agent{url}", data=data, headers={"X-Offset": str(offset)}, **options) as answer:
        return answer.status, await answer.json()


def file_args(w, name="a b.bin", **changed):
    return {"dir": w.dir, "name": name, "size": len(DATA), "mtime": 1700000000000, "overwrite": False} | changed


async def cut_after(w, url, offset, data):
    """Sends a part of a body and hangs up."""
    reader, writer = await asyncio.open_unix_connection(f"{w.dir}/agent.sock")
    writer.write(f"PUT {url} HTTP/1.1\r\nHost: agent\r\nX-Offset: {offset}\r\nContent-Length: {len(DATA) - offset}\r\n"
                 f"\r\n".encode() + data)
    await writer.drain()
    await asyncio.sleep(0.2)
    writer.close()


@in_world(areas=AREA)
async def test_an_upload_goes_on_where_it_was_cut(w):
    b = await w.browser(unlocked=True)
    answer = (await b.req("files.upload", **file_args(w)))["data"]
    assert answer["offset"] == 0 and answer["url"].startswith("/up/")
    await cut_after(w, answer["url"], 0, DATA[:1_000_000])
    await eventually(lambda: not w.app.transfers._running)
    again = (await b.req("files.upload", **file_args(w)))["data"]
    assert again["offset"] == 1_000_000 and again["url"] != answer["url"]
    assert not w.root.lines()                                   # not saved yet: no line
    status, saved = await put(w, again["url"], DATA[1_000_000:], 1_000_000)
    assert (status, saved) == (200, {"saved": f"{w.dir}/a b.bin"})
    with open(f"{w.dir}/a b.bin", "rb") as file:
        assert hashlib.sha256(file.read()).digest() == hashlib.sha256(DATA).digest()
    line, = w.root.lines()
    assert line["ev"] == "use" and line["sid"] == b.ready["sid"]
    assert line["detail"]["act"] == "files.upload" and line["detail"]["args"]["name"] == "a b.bin"
    async with w.http.put(f"http://agent{again['url']}", data=b"x", headers={"X-Offset": "0"}) as answer:
        assert answer.status == 404                             # a token is good once


@in_world(areas=AREA)
async def test_a_new_try_takes_over_from_one_that_only_seems_to_live(w):
    b = await w.browser(unlocked=True)
    first = (await b.req("files.upload", **file_args(w)))["data"]
    reader, writer = await asyncio.open_unix_connection(f"{w.dir}/agent.sock")
    writer.write(f"PUT {first['url']} HTTP/1.1\r\nHost: agent\r\nX-Offset: 0\r\nContent-Length: {len(DATA)}\r\n\r\n"
                 .encode() + DATA[:500_000])
    await writer.drain()
    await eventually(lambda: any(name.endswith(".vpc-part") and os.path.getsize(f"{w.dir}/{name}") == 500_000
                                 for name in os.listdir(w.dir)))
    second = (await b.req("files.upload", **file_args(w)))["data"]
    assert second["offset"] == 500_000
    assert (await put(w, second["url"], DATA[500_000:], 500_000))[1] == {"saved": f"{w.dir}/a b.bin"}
    writer.close()


@in_world(areas=AREA)
async def test_uploads_that_are_refused(w):
    b = await w.browser(unlocked=True)
    for name in ("../x", "", "a/b", "..", "x\ny"):
        assert not (await b.req("files.upload", **file_args(w, name)))["ok"]
    os.symlink("/etc/hostname", f"{w.dir}/link")
    assert (await b.req("files.upload", **file_args(w, "link", overwrite=True)))["extra"]["reason"] == "link"
    url = (await b.req("files.upload", **file_args(w, size=5)))["data"]["url"]
    assert await put(w, url, b"12345", 3) == (200, {"offset": 0})                # the wrong place: say the right one
    url = (await b.req("files.upload", **file_args(w, size=5)))["data"]["url"]
    status, answer = await put(w, url, b"123456789")
    assert status == 400 and answer["code"] == "bad_args" and answer["ok"] is False
    url = (await b.req("files.upload", **file_args(w, size=5)))["data"]["url"]
    assert (await put(w, url, b"12345", "-1"))[0] == 400
    url = (await b.req("files.upload", **file_args(w, size=5)))["data"]["url"]
    assert (await put(w, url, b"123"))[1] == {"offset": 3}
    assert not w.root.lines()
    locked = await w.browser("laptop")
    assert (await locked.req("files.upload", **file_args(w)))["code"] == "locked"


async def get(w, url):
    async with w.http.get(f"http://agent{url}") as answer:
        return answer.status, dict(answer.headers), await answer.read()


@in_world(areas=AREA)
async def test_downloads(w):
    b = await w.browser(unlocked=True)
    os.mkdir(f"{w.dir}/folder")
    for path in (f"{w.dir}/Ünï 'x'.bin", f"{w.dir}/folder/inside.bin"):
        with open(path, "wb") as file:
            file.write(DATA)
    answer = (await b.req("files.download", items=[f"{w.dir}/Ünï 'x'.bin"]))["data"]
    assert answer["name"] == "Ünï 'x'.bin"
    async with w.http.head(f"http://agent{answer['url']}") as head:
        assert head.status == 200 and "attachment" in head.headers["Content-Disposition"]
    status, headers, body = await get(w, answer["url"])
    assert status == 200 and body == DATA and headers["Content-Length"] == str(len(DATA))
    assert headers["Content-Disposition"] == "attachment; filename*=UTF-8''%C3%9Cn%C3%AF%20%27x%27.bin"
    assert (await get(w, answer["url"]))[0] == 404
    answer = (await b.req("files.download", items=[f"{w.dir}/folder"]))["data"]
    _, headers, body = await get(w, answer["url"])
    assert "Content-Length" not in headers
    assert zipfile.ZipFile(io.BytesIO(body)).read("folder/inside.bin") == DATA
    late = (await b.req("files.download", items=[f"{w.dir}/folder"]))["data"]["url"]
    w.later(61)
    assert (await get(w, late))[0] == 404
    assert (await get(w, "/dl/nonsense"))[0] == 404
    up = (await b.req("files.upload", **file_args(w, "c")))["data"]["url"]
    assert (await get(w, up.replace("/up/", "/dl/")))[0] == 404


def _breaking(kind):
    async def handler(ctx, args):
        async def writer(write):
            if kind == "zip":                   # the first item goes through whole, the second is not there
                await asyncio.to_thread(files.zip_to, write, [__file__, "/no/such/file"])
            await write(b"x" * 1000)
            if kind == "raise":
                raise RuntimeError("inside")
        return {"url": ctx.transfer.download("x", writer, 2000 if kind == "short" else None), "name": "x"}
    return handler


def test_a_cut_download_does_not_look_whole():
    async def run(kind):
        async with World(areas={"files": {"HANDLERS": {"files.download": _breaking(kind)}}}) as w:
            b = await w.browser(unlocked=True)
            url = (await b.req("files.download", items=["/x"]))["data"]["url"]
            try:
                await get(w, url)
            except aiohttp.ClientError:
                return
            raise AssertionError(kind)
    for kind in ("raise", "short", "zip"):
        asyncio.run(run(kind))


class Slow:
    """A download whose reader has stopped reading; its writer sits in a thread."""

    def __init__(self):
        self.ended = asyncio.Event()

    async def handler(self, ctx, args):
        def work(write):
            while True:
                write(bytes(1 << 20))

        async def writer(write):
            try:
                await asyncio.to_thread(work, write)
            finally:
                self.ended.set()
        return {"url": ctx.transfer.download("x", writer), "name": "x"}


def test_lock_everything_cuts_transfers_and_the_idle_lock_does_not():
    async def run():
        slow = Slow()
        async with World(areas={"files": {"HANDLERS": {"files.download": slow.handler, "files.upload": upload}}}) as w:
            b = await w.browser(unlocked=True)
            unused = (await b.req("files.download", items=["/x"]))["data"]["url"]
            url = (await b.req("files.download", items=["/x"]))["data"]["url"]
            reader, writer = await asyncio.open_unix_connection(f"{w.dir}/agent.sock")
            writer.write(f"GET {url} HTTP/1.1\r\nHost: agent\r\n\r\n".encode())
            await reader.read(1000)
            w.root.event("locked", sid=b.ready["sid"], reason="idle")
            await b.kind("locked")
            assert (await get(w, unused))[0] == 404
            await asyncio.sleep(0.2)
            assert len(w.app.transfers._running) == 1 and not slow.ended.is_set()
            w.root.event("lock_all")
            await asyncio.wait_for(slow.ended.wait(), 3)
            await eventually(lambda: not w.app.transfers._running)
            writer.close()
    asyncio.run(run())


@in_world(areas=AREA)
async def test_at_most_eight_at_once(w):
    b = await w.browser(unlocked=True)
    open_ones = []
    for n in range(8):
        url = (await b.req("files.upload", **file_args(w, f"f{n}")))["data"]["url"]
        reader, writer = await asyncio.open_unix_connection(f"{w.dir}/agent.sock")
        writer.write(f"PUT {url} HTTP/1.1\r\nHost: agent\r\nX-Offset: 0\r\nContent-Length: 3000000\r\n\r\nabc".encode())
        open_ones.append(writer)
    await eventually(lambda: len(w.app.transfers._running) == 8)
    url = (await b.req("files.upload", **file_args(w, "more")))["data"]["url"]
    assert (await put(w, url, b"x"))[1]["code"] == "busy"
    for writer in open_ones:
        writer.close()
    await eventually(lambda: not w.app.transfers._running)
