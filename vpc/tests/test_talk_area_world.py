"""What the tests of the talk area stand on: the real agent with a sound server and a sound program of the test's own,
and a browser that talks. No tests."""
import asyncio
import json
import os
from pathlib import Path

import aiohttp
from test_agent_core_world import World, eventually
from test_talk_devices import Room

from vpc.agent.areas import talk
from vpc.agent.devices import sound

CHILD = Path(__file__).parent / "data" / "talk" / "child.py"


class PC:
    def __init__(self, w, room, log, b):
        self.w, self.room, self.log, self.b = w, room, log, b

    def heard(self, kind=None) -> list[dict]:
        found = [json.loads(line) for line in self.log.read_text().splitlines()]
        return found if kind is None else [one for one in found if one["k"] == kind]

    def configs(self) -> list[dict]:
        return [one["config"] for one in self.heard("config")]

    def events(self, ev: str) -> list[dict]:
        return [line["detail"] for line in self.w.root.lines() if line["ev"] == ev]

    async def open(self, b=None, **args):
        """`talk.open` and the socket with its ticket."""
        answer = await (b or self.b).req("talk.open", **{"rtc": False} | args)
        assert answer["ok"], answer
        ws = await self.w.socket("/ws/talk")
        await ws.send_str(json.dumps(answer["data"]))
        return ws

    async def line(self, b=None, **args):
        """The same, read until the line is open."""
        ws = await self.open(b, **args)
        await named(ws, "state")
        return ws

    async def over(self, count: int) -> list[dict]:
        """Waits until so many lines have ended -> what the log says of each."""
        await eventually(lambda: len(self.events("talk_close")) >= count)
        return self.events("talk_close")


def on_pc(env: dict | None = None):
    """@on_pc() async def test_x(pc): an unlocked phone at an agent that runs this area."""
    def wrap(function):
        def test(tmp_path, monkeypatch):
            room = Room()
            monkeypatch.setattr(sound, "OPEN", lambda: room)    # first of all: never the sound server of this PC
            monkeypatch.setattr(talk, "PROGRAM", CHILD)
            log = tmp_path / "child.log"
            log.touch()
            desktop = {"DISPLAY": ":99", "WAYLAND_DISPLAY": "", "TALK_LOG": str(log),
                       "DBUS_SESSION_BUS_ADDRESS": f"unix:path={tmp_path}/no-bus"} | (env or {})

            async def run():
                async with World(areas={"talk": talk}, env=desktop) as w:
                    pc = PC(w, room, log, await w.browser(unlocked=True))
                    await function(pc)
                left = [one["pid"] for one in pc.heard("config") if os.path.exists(f"/proc/{one['pid']}")]
                assert not left, "a child is left"
            asyncio.run(run())
        test.__name__, test.__doc__ = function.__name__, function.__doc__
        return test
    return wrap


async def to(ws, **message):
    await ws.send_str(json.dumps(message))


async def until(ws, fits, seconds: float = 5) -> dict:
    """The next message of JSON that fits; voice and the rest are passed over."""
    while True:
        message = await asyncio.wait_for(ws.receive(), seconds)
        if message.type == aiohttp.WSMsgType.TEXT:
            said = json.loads(message.data)
            if fits(said):
                return said
        elif message.type != aiohttp.WSMsgType.BINARY:
            raise ConnectionError(f"the socket ended: {message}")


async def named(ws, t: str, seconds: float = 5) -> dict:
    return await until(ws, lambda said: said["t"] == t, seconds)


async def rest(ws) -> list[dict]:
    """What still comes, until the socket ends."""
    found = []
    while (message := await asyncio.wait_for(ws.receive(), 5)).type in (aiohttp.WSMsgType.TEXT,
                                                                        aiohttp.WSMsgType.BINARY):
        if message.type == aiohttp.WSMsgType.TEXT:
            found.append(json.loads(message.data))
    return found


async def ends(ws) -> str:
    """The reason of the `closed` that ends this socket."""
    return [one["reason"] for one in await rest(ws) if one["t"] == "closed"][-1]
