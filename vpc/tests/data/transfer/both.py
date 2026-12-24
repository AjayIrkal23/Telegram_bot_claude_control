"""Two PCs for the tests of files that go from one to the other: two real agents, with a TLS line between them."""

import asyncio
import functools
import json
import os
import secrets

from line import Line, certificate
from test_agent_core_world import World, eventually

import chatfiles
from vpc.agent.areas import files, transfers

AREAS = {"files": files, "transfers": transfers}
HOST = "pc-girni.docketrun.in"


class Both:
    """w: mercy, from which the files go. g: girni, where they arrive. a, b: the page, connected with each."""

    def __init__(self, tmp_path):
        self.tmp, self.here, self.there = tmp_path, tmp_path / "here", tmp_path / "there"
        self.here.mkdir()
        self.there.mkdir()
        self.cert = certificate(tmp_path, HOST)

    async def __aenter__(self):
        self.g = await World(areas=AREAS, pc="girni", host=HOST, shared=True).__aenter__()
        self.line = await Line(self.cert, f"{self.g.dir}/agent.sock").start()
        front = {"addr": f"127.0.0.1:{self.line.port}"}
        self.w = await World(areas=AREAS, front=front, peer_ca=str(self.cert)).__aenter__()
        self.a, self.b = await self.w.browser(unlocked=True), await self.g.browser(unlocked=True)
        return self

    async def __aexit__(self, *_):
        await self.w.__aexit__()
        await self.line.stop()
        await self.g.__aexit__()

    def make(self, **sizes) -> dict[str, bytes]:
        made = {name: os.urandom(size) for name, size in sizes.items()}
        for name, data in made.items():
            (self.here / name).write_bytes(data)
        return made

    async def address(self, name, size, overwrite=False) -> str:
        args = {"dir": str(self.there), "name": name, "size": size, "mtime": 1, "overwrite": overwrite}
        answer = await self.b.req("files.upload", **args)
        assert answer["ok"], answer
        return answer["data"]["url"].removeprefix("/up/")

    async def hand_over(self, names, up=None, size=None, **more):
        """What the page does -> (status, what mercy says)."""
        if up is None:
            up = [await self.address(name, (self.here / name).stat().st_size) for name in names]
        if size is None:
            size = sum((self.here / name).lstat().st_size for name in names)
        found = await self.a.req("files.download", items=[str(self.here / name) for name in names])
        query = {"to": "girni", "up": ".".join(up), "of": str(len(names)), "all": str(size)}
        query["copy"] = secrets.token_hex(6)
        async with self.w.http.get(f"http://agent{found['data']['url']}", params=query | more) as answer:
            text = await answer.text()
            return answer.status, json.loads(text) if text.startswith("{") else text

    def row(self, world=None) -> dict | None:
        rows = (world or self.w).app.transfers.book.shown([])
        return rows[0] if rows else None

    async def over(self, state, seconds=15) -> dict:
        await eventually(lambda: self.row()["state"] != "running", seconds)
        assert self.row()["state"] == state, self.row()
        return self.row()

    def arrived(self) -> dict[str, bytes]:
        return {path.name: path.read_bytes() for path in self.there.iterdir() if not path.name.endswith(".vpc-part")}


def between(work):
    """@between async def test_x(p): … runs with two PCs."""

    @functools.wraps(work)
    def test(tmp_path, monkeypatch):
        monkeypatch.setattr(chatfiles, "BOOK", tmp_path / "went.json")
        monkeypatch.setenv("VPC_TEST", "1")

        async def run():
            async with Both(tmp_path) as both:
                await work(both)

        asyncio.run(run())

    del test.__wrapped__  # else pytest looks for the arguments of `work`
    return test
