"""Files of root over HTTP, carried to and from vpc-root's `stream`."""
import json

import aiohttp
import pytest
from test_agent_core_transfer import DATA, file_args, get, put
from test_agent_core_world import in_world

from vpc.agent.context import VpcError


class RootFiles:
    def __init__(self):
        self.got, self.end, self.stop_at = b"", {"ok": True, "data": {"saved": "/etc/x"}}, None

    async def give(self, message, reader, writer):
        for start in range(0, len(DATA), 200_000):
            writer.write(DATA[start:start + 200_000])
            await writer.drain()

    async def give_zip(self, message, reader, writer):
        """Pieces behind their length, one of length 0 at the end. `stop_at`: so many bytes, then it closes."""
        sizes = [1, 1_000_000, 70_000, len(DATA) - 1_070_001]
        whole, at = b"", 0
        for size in sizes:
            whole, at = whole + size.to_bytes(4, "big") + DATA[at:at + size], at + size
        writer.write((whole + bytes(4))[:self.stop_at])
        await writer.drain()

    async def take(self, message, reader, writer):
        while data := await reader.read(65536):
            self.got += data
            if self.stop_at and len(self.got) >= self.stop_at:
                break
        writer.write(json.dumps({"id": 1} | self.end).encode() + b"\n")
        await writer.drain()


@in_world()
async def test_a_file_of_root_comes_whole(w):
    root = RootFiles()
    b = await w.browser(unlocked=True)
    for size, name, items, give in ((None, "etc.zip", ["/etc"], root.give_zip),
                                    (len(DATA), "shadow", ["/etc/shadow"], root.give)):
        w.root.streams["stream"], w.root.answers["stream"] = give, {"size": size}
        w.root.acts["rfiles.download"] = {"result": {"token": "T"}}
        answer = (await b.signed("rfiles.download", items=items))["data"]
        assert answer["url"].startswith("/dl/") and "T" not in answer["url"].split("/")[2:]
        status, headers, body = await get(w, answer["url"])
        assert status == 200 and body == DATA and name in headers["Content-Disposition"]
        assert w.root.of("stream")[-1]["token"] == "T" and w.root.of("stream")[-1]["sid"] == b.ready["sid"]
    w.root.answers["stream"] = {"size": len(DATA) + 1}          # it ended early
    url = (await b.signed("rfiles.download", items=["/etc/shadow"]))["data"]["url"]
    try:
        await get(w, url)
        raise AssertionError("it looked whole")
    except aiohttp.ClientError:
        pass
    w.root.answers["stream"] = VpcError("failed", "No permission.")
    url = (await b.signed("rfiles.download", items=["/etc/shadow"]))["data"]["url"]
    async with w.http.get(f"http://agent{url}") as answer:
        assert answer.status == 400 and (await answer.json())["msg"] == "No permission."


@in_world()
async def test_a_zip_of_root_that_was_cut_does_not_look_whole(w):
    root = RootFiles()
    w.root.streams["stream"], w.root.answers["stream"] = root.give_zip, {"size": None}
    w.root.acts["rfiles.download"] = {"result": {"token": "T"}}
    b = await w.browser(unlocked=True)
    whole = len(DATA) + 5 * 4
    # without the last piece, inside its length, between two pieces, inside a piece, inside a length, at once
    for root.stop_at in (whole - 4, whole - 1, 4 + 1, 500_000, 2, 0):
        url = (await b.signed("rfiles.download", items=["/etc"]))["data"]["url"]
        with pytest.raises(aiohttp.ClientError):
            await get(w, url)
    root.stop_at = None
    url = (await b.signed("rfiles.download", items=["/etc"]))["data"]["url"]
    assert (await get(w, url))[2] == DATA


@in_world()
async def test_an_upload_as_root(w):
    root = RootFiles()
    w.root.streams["stream"] = root.take
    w.root.answers["stream"] = {"offset": 1_000_000}
    w.root.acts["rfiles.upload"] = {"result": {"token": "T", "offset": 1_000_000}}
    b = await w.browser(unlocked=True)

    async def url():
        root.got = b""
        answer = (await b.signed("rfiles.upload", **file_args(w, dir="/etc")))["data"]
        assert set(answer) == {"url", "offset", "id"} and answer["offset"] == 1_000_000
        return answer["url"]
    assert await put(w, await url(), DATA[1_000_000:], 1_000_000) == (200, {"saved": "/etc/x"})
    assert root.got == DATA[1_000_000:]
    assert await put(w, await url(), DATA, 0) == (200, {"offset": 1_000_000})
    root.end = {"ok": False, "code": "failed", "msg": "The disk is full.", "extra": {"reason": "full"}}
    status, answer = await put(w, await url(), DATA[1_000_000:], 1_000_000)
    assert status == 400 and (answer["code"], answer["msg"]) == ("failed", "The disk is full.")
    root.stop_at = 200_000                                      # it says so in the middle, not at the end
    status, answer = await put(w, await url(), DATA[1_000_000:], 1_000_000)
    assert answer["msg"] == "The disk is full."
    root.end, root.stop_at = {"ok": True, "data": {"offset": 1_200_000}}, None
    assert (await put(w, await url(), DATA[1_000_000:1_200_000], 1_000_000))[1] == {"offset": 1_200_000}
    assert not w.root.lines()                                   # vpc-root has its own line for it
