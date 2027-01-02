"""rfiles.* and term.root.* through all the real parts: a phone, the front, the door, vpc-agent and vpc-root (test mode,
so as the own user and without a scope). The bytes of uploads, downloads and a terminal go the whole way."""
import asyncio
import hashlib
import io
import json
import os
import shutil
import subprocess
import sys
import zipfile
from contextlib import asynccontextmanager
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).with_name("e2e")))
from client import MERCY, Device  # noqa: E402
from stack import PIN, Stack  # noqa: E402

pytestmark = pytest.mark.skipif(not shutil.which("go"), reason="the front and the door are built with Go")

DATA = os.urandom(5 * 1024 * 1024 + 7)              # more than one block of the sum
BLOCK = 4 * 1024 * 1024


@pytest.fixture(scope="module")
def stack():
    with Stack() as running:
        try:
            yield running
        finally:                                    # exit-empty off: the tmux server of the terminals stays
            for pc in running.pcs.values():
                subprocess.run(["tmux", "-S", str(pc.dir / "root/term.sock"), "kill-server"],
                               capture_output=True, timeout=10)


def run(test):
    asyncio.run(asyncio.wait_for(test, 90))


@asynccontextmanager
async def unlocked(stack):
    pc = stack.pcs["mercy"]
    async with Device(stack, "mercy") as phone:
        await phone.connect()
        await phone.pair((await asyncio.to_thread(pc.admin, "pair"))["code"])
        await phone.auth()
        assert (await phone.ask("unlock", seal=phone.seal(pin=PIN)))["ok"]
        yield phone


def sum_of(data: bytes) -> str:
    """contracts 22.6: SHA-256 over the digests of the blocks of 4 MiB."""
    return hashlib.sha256(b"".join(hashlib.sha256(data[at:at + BLOCK]).digest()
                                   for at in range(0, len(data), BLOCK))).hexdigest()


async def done(phone, act: str, args: dict, **more):
    answer = await phone.signed(act, args, **more)
    assert answer["ok"], (act, answer)
    return answer["data"]


async def put(phone, url: str, body: bytes, offset: int, want: str) -> tuple[int, dict]:
    async with phone.http.put(phone.url(f"{url}?sum={want}"), data=body,
                              headers={"X-Offset": str(offset), "Origin": MERCY}) as answer:
        return answer.status, await answer.json()


def test_files_of_root_go_up_and_down(stack):
    async def test():
        folder = stack.dir / "up"
        folder.mkdir()
        async with unlocked(stack) as phone:
            args = {"dir": str(folder), "name": "a.bin", "size": len(DATA), "mtime": 5, "overwrite": False}
            first = await done(phone, "rfiles.upload", args)
            assert first["offset"] == 0 and first["url"].startswith("/up/")
            status, said = await put(phone, first["url"], DATA, 0, sum_of(DATA))
            assert (status, said) == (200, {"saved": str(folder / "a.bin"), "checked": True})
            assert (folder / "a.bin").read_bytes() == DATA

            # the answer got lost: the page asks again and sends what is left, which is nothing
            again = await done(phone, "rfiles.upload", args)
            assert again["offset"] == len(DATA)
            status, said = await put(phone, again["url"], b"", len(DATA), sum_of(DATA))
            assert (status, said) == (200, {"saved": str(folder / "a.bin"), "checked": True})
            assert sorted(path.name for path in folder.iterdir()) == ["a.bin"]

            # the body ends early, and the next one goes on there
            args = {**args, "name": "b.bin"}
            first = await done(phone, "rfiles.upload", args)
            status, said = await put(phone, first["url"], DATA[:1_000_000], 0, sum_of(DATA))
            assert (status, said) == (200, {"offset": 1_000_000}), said
            again = await done(phone, "rfiles.upload", args)
            assert again["offset"] == 1_000_000
            status, said = await put(phone, again["url"], DATA[1_000_000:], 1_000_000, sum_of(DATA))
            # vpc-root compares all that lies on its disk, so the part that the agent never saw counts too
            assert status == 200 and said["saved"] == str(folder / "b.bin") and said["checked"] is True, said
            assert (folder / "b.bin").read_bytes() == DATA

            # what arrives damaged gets no name
            first = await done(phone, "rfiles.upload", {**args, "name": "c.bin"})
            status, said = await put(phone, first["url"], DATA, 0, sum_of(DATA[::-1]))
            assert status == 422 and said["extra"]["reason"] == "sum" and not (folder / "c.bin").exists(), said

            one = await done(phone, "rfiles.download", {"items": [str(folder / "a.bin")]})
            assert one["name"] == "a.bin" and one["url"].startswith("/dl/")
            async with phone.http.get(phone.url(one["url"])) as answer:
                assert answer.status == 200 and await answer.read() == DATA
            both = await done(phone, "rfiles.download", {"items": [str(folder / "a.bin"), str(folder / "b.bin")]})
            assert both["name"] == "up.zip"
            async with phone.http.get(phone.url(both["url"])) as answer:
                assert answer.status == 200
                with zipfile.ZipFile(io.BytesIO(await answer.read())) as found:
                    assert sorted(found.namelist()) == ["a.bin", "b.bin"] and found.read("b.bin") == DATA

            job = (await done(phone, "rfiles.search", {"root": str(folder), "q": "b.b", "content": False}))["job"]
            assert (await phone.ask("sub", topic="jobs", args={}))["ok"]
            rows: list = []
            while True:
                said = (await phone.wait("ev"))["data"]
                mine = next((one for one in said.get("rows", []) if one["id"] == job), None)
                if mine:
                    rows = mine.get("rows") or rows
                    if mine["state"] != "running":
                        break
            assert mine["state"] == "done" and "b.bin" in json.dumps(rows), mine

    run(test())


class Screen:
    """What a terminal socket has brought: the bytes that were drawn and the messages."""
    def __init__(self, socket):
        self.socket, self.drawn, self.said = socket, b"", []

    async def until(self, ready, seconds: float = 15):
        async def look():
            while not ready():
                message = await self.socket.receive()
                if message.type.name == "BINARY":
                    self.drawn += message.data
                elif message.type.name == "TEXT":
                    self.said.append(json.loads(message.data))
                else:
                    raise ConnectionError((message.data, self.said, self.drawn[-300:]))
        await asyncio.wait_for(look(), seconds)

    async def type(self, line: str, shows: bytes):
        await self.socket.send_bytes(line.encode() + b"\r")
        await self.until(lambda: shows in self.drawn)


def test_a_root_terminal_from_the_phone(stack):
    async def test():
        folder = stack.dir / "here"
        folder.mkdir()
        async with unlocked(stack) as phone:
            asked = await phone.signed("term.root.new", {"cols": 80, "rows": 24, "folder": str(folder)})
            assert asked["code"] == "need_pin", asked                     # every time, also right after the unlock
            term = (await done(phone, "term.root.new", {"cols": 80, "rows": 24, "folder": str(folder)},
                               seal=phone.seal(pin=PIN)))["id"]
            ticket = (await done(phone, "term.root.attach", {"id": term, "cols": 80, "rows": 24}))["ticket"]
            async with phone.http.ws_connect(phone.url("/ws/term"), headers={"Origin": MERCY}) as socket:
                screen = Screen(socket)
                await socket.send_json({"ticket": ticket})
                await screen.until(lambda: screen.said)
                assert screen.said[0] == {"t": "ok", "id": term, "title": "here", "root": True}
                await screen.type("echo vpc-$((6*7))", b"vpc-42")
                await screen.until(lambda: any(one["t"] == "state" for one in screen.said))
                state = next(one for one in screen.said if one["t"] == "state")
                assert set(state) == {"t", "alternate_on", "mouse", "command", "folder", "dead", "status"}, state
                await socket.send_json({"t": "seen", "on": True})         # the agent's, vpc-root passes it over
                await socket.send_json({"t": "resize", "cols": 100, "rows": 30})
                await asyncio.sleep(0.5)
                await screen.type("stty size", b"30 100")

                text = (await done(phone, "term.root.history", {"id": term, "lines": 200}))["text"]
                assert "vpc-42" in text and "30 100" in text, text
                await done(phone, "term.root.paste", {"id": term, "text": "echo pasted-$((1+1))"})
                await screen.until(lambda: b"echo pasted-$" in screen.drawn)     # it stands on the line
                await screen.type("", b"pasted-2")

                await done(phone, "term.root.rename", {"id": term, "title": "the roof"})
                assert (await phone.ask("sub", topic="terms", args={}))["ok"]
                mine, = [row for row in (await phone.wait("ev"))["data"]["rows"] if row["root"]]
                assert (mine["id"], mine["title"], mine["viewers"], mine["dead"]) == (term, "the roof", 1, False), mine

                await done(phone, "term.root.close", {"id": term, "everything": True})
                await screen.until(lambda: any(one["t"] == "exit" for one in screen.said))
                assert screen.said[-1] == {"t": "exit", "status": None}
            answer = await phone.signed("term.root.history", {"id": term, "lines": 10})
            assert answer["code"] == "not_found", answer

    run(test())
