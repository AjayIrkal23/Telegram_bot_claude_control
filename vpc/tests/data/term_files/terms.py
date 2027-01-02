"""What the tests of terminals share: the real agent with a real tmux in a folder of its own, and the app's side of a
view. The bot's server `claude-rc` and the app's real `vpc-term` are never met."""
import asyncio
import json
import os
import subprocess
import uuid
from contextlib import asynccontextmanager

import pytest
from test_agent_core_world import World, eventually

import sessions
from vpc.agent.areas import terminal

SIZE = {"cols": 100, "rows": 30}


@pytest.fixture(autouse=True)
def own_shell(monkeypatch, tmp_path):
    """A plain shell instead of his, which would write into his history; and a tmux server for Claude of the test's own."""
    home = tmp_path / "home"
    home.mkdir()
    env = {"HOME": str(home), "SHELL": "/bin/bash", "LANG": "C.UTF-8", "PATH": "/usr/bin:/bin", "TERM": "tmux-256color",
           "COLORTERM": "truecolor", "XDG_RUNTIME_DIR": f"/run/user/{os.getuid()}",
           "DISPLAY": ":1"}                         # a guess of the login, which what the desktop says goes over
    monkeypatch.setattr(sessions, "login_env", lambda: dict(env))
    own = f"vpct-{uuid.uuid4().hex[:8]}"            # never sessions.SOCKET at the end: that may be his real one again
    monkeypatch.setattr(sessions, "SOCKET", own)
    yield
    subprocess.run(["tmux", "-L", own, "kill-server"], capture_output=True, timeout=10)
    socket = f"/tmp/tmux-{os.getuid()}/{own}"
    if os.path.exists(socket):
        os.unlink(socket)


@asynccontextmanager
async def desk(**config):
    """The agent with this area, and a browser that is unlocked: `w.b`."""
    async with World(areas={"terminal": terminal}, **{"env": {"DISPLAY": ":9"}, **config}) as w:
        w.root.answers["read"] = []
        w.terms = terminal.of(w.app)
        w.b = await w.browser(unlocked=True)
        try:
            yield w
        finally:
            await w.terms.tmux.run("kill-server")


async def do(w, act: str, **args):
    """The answer of an action, which has to be a good one."""
    answer = await w.b.req(act, **args)
    assert answer["ok"], answer
    return answer["data"]


async def refused(w, act: str, **args) -> dict:
    answer = await w.b.req(act, **args)
    assert not answer["ok"], answer
    return answer


async def new(w, folder, **more) -> str:
    answer = await do(w, "term.new", folder=str(folder), **{**SIZE, **more})
    assert set(answer) == {"id"} and len(answer["id"]) == 9
    return answer["id"]


async def text(w, term: str, lines: int = 1000) -> str:
    answer = await do(w, "term.history", id=term, lines=lines)
    assert set(answer) == {"text"}
    return answer["text"]


async def shows(w, term: str, wanted: str, seconds: float = 20) -> str:
    end = asyncio.get_running_loop().time() + seconds
    while wanted not in (seen := await text(w, term)):
        assert asyncio.get_running_loop().time() < end, f"{wanted!r} not in {seen[-2000:]!r}"
        await asyncio.sleep(0.05)
    return seen


async def rows(w) -> list[dict]:
    """The topic `terms`, read anew."""
    w.terms._seen = (-1e9, [])
    return (await w.app.topics.read_once("terms"))["rows"]


async def in_front(w, term: str, command: str, seconds: float = 20) -> None:
    """Waits until this program runs in it."""
    end = asyncio.get_running_loop().time() + seconds
    while (now := next(row["command"] for row in await rows(w) if row["id"] == term)) != command:
        assert asyncio.get_running_loop().time() < end, f"{now} and not {command}"
        await asyncio.sleep(0.05)


class View:
    """The app's side of /ws/term: it draws everything at once unless `draws` is False."""

    def __init__(self, ws):
        self.ws, self.out, self.said, self.draws, self.drawn, self.over = ws, b"", [], True, 0, False
        self.task = asyncio.ensure_future(self._read())

    async def _read(self):
        async for message in self.ws:
            if isinstance(message.data, bytes):
                assert len(message.data) <= 64 * 1024
                self.out += message.data
                if self.draws:
                    await self.ack()
            else:
                self.said.append(json.loads(message.data))
        self.over = True

    async def ack(self):
        self.drawn = len(self.out)
        await self.ws.send_str(json.dumps({"t": "ack", "n": self.drawn}))

    async def key(self, data: bytes):
        await self.ws.send_bytes(data)

    async def say(self, **message):
        await self.ws.send_str(json.dumps(message))

    async def sees(self, wanted: bytes, seconds: float = 20):
        await eventually(lambda: wanted in self.out, seconds)

    def last(self, kind: str) -> dict | None:
        return next((one for one in reversed(self.said) if one["t"] == kind), None)

    async def close(self):
        await self.ws.close()
        await self.task


async def view(w, term: str, **size) -> View:
    ticket = (await do(w, "term.attach", id=term, **{**SIZE, **size}))["ticket"]
    ws = await w.socket("/ws/term")
    await ws.send_str(json.dumps({"ticket": ticket}))
    seen = View(ws)
    await eventually(lambda: seen.said, 20)
    assert seen.said[0]["t"] == "ok", seen.said
    return seen


def clients(w) -> int:
    done = subprocess.run([*w.terms.tmux.argv, "list-clients"], capture_output=True, text=True)
    return len(done.stdout.splitlines())
