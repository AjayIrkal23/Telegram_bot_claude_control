"""What the tests of the screen in the agent stand on: a PC with a child of the test's own, and a browser that watches.
No tests."""
import asyncio
import json
import os
from pathlib import Path

import aiohttp
import httpx
from test_agent_core_world import World

import face_guard
from vpc.agent.areas import screen

DATA = Path(__file__).parent / "data" / "screen"
MERCY = json.loads((DATA / "mercy.json").read_text())
GIRNI = "Monitors: 1\n 0: +*DP-3 1920/527x1080/296+0+0  DP-3\n"
WANTS = {"codecs": ["avc1.42C028", "vp8"], "maxw": 1280, "fps": 30, "kbit": 1500, "audio": False, "rtc": True}


class Desk:
    """A PC whose busctl and xrandr say what the test wants, and whose Face Guard is `guard`."""

    def __init__(self, folder: Path, deaf=False):
        self.bin, self.log = folder / "bin", folder / "child.log"
        self.bin.mkdir()
        self.log.touch()
        self.guard = httpx.ConnectError("nobody")
        self.answers("busctl", json.dumps(MERCY))
        self.answers("xrandr", GIRNI)
        self.config = {"screen_cmd": ["/usr/bin/python3", str(DATA / "child.py"), str(self.log)] + ["deaf"] * deaf,
                       "env": {"PATH": f"{self.bin}:/usr/bin:/bin", "XDG_SESSION_TYPE": "wayland",
                               "DBUS_SESSION_BUS_ADDRESS": f"unix:path={folder}/no-bus"}}

    def answers(self, program: str, text: str | None):
        (self.bin / f"{program}.txt").write_text(text or "")
        script = self.bin / program
        script.write_text(f"#!/bin/sh\n{'exit 1' if text is None else f'exec cat {self.bin}/{program}.txt'}\n")
        script.chmod(0o755)

    async def call(self, method, path):
        assert (method, path) == ("GET", "/api/status")
        if isinstance(self.guard, Exception):
            raise face_guard.Unreachable("no") from self.guard
        return {"state": self.guard}

    def heard(self, *kinds) -> list[dict]:
        found = [json.loads(line) for line in self.log.read_text().splitlines()]
        return [one for one in found if one["t"] in kinds] if kinds else found


def on_desk(deaf=False, **config):
    """@on_desk() async def test_x(w, desk, b): an unlocked browser at an agent that runs this area."""
    def wrap(function):
        def test(tmp_path, monkeypatch):
            desk = Desk(tmp_path, deaf)
            monkeypatch.setattr(face_guard, "call", desk.call)
            monkeypatch.setattr(face_guard, "URL", "http://guard")
            monkeypatch.setattr(screen, "LOOK", 0.05)

            async def run():
                async with World(areas={"screen": screen}, **desk.config | config) as w:
                    async def caps():
                        w.app.dispatch.caps = {"desktop": True, "own": True}
                        return w.app.dispatch.caps
                    w.app.dispatch.ask_caps = caps
                    await function(w, desk, await w.browser(unlocked=True))
                pids = [one["pid"] for one in desk.heard("config")]
                assert not [pid for pid in pids if os.path.exists(f"/proc/{pid}")], "a child is left"
            asyncio.run(run())
        test.__name__, test.__doc__ = function.__name__, function.__doc__
        return test
    return wrap


async def watch(w, b, monitor="DP-4", **more):
    answer = await b.req("screen.open", monitor=monitor, **WANTS | more)
    assert answer["ok"], answer
    ws = await w.socket("/ws/screen")
    await ws.send_str(json.dumps(answer["data"]))
    first = await asyncio.wait_for(ws.receive(), 5)
    assert first.type == aiohttp.WSMsgType.TEXT and json.loads(first.data)["t"] == "video", first
    return ws


async def to(ws, **message):
    await ws.send_str(json.dumps(message))


async def rest(ws) -> list:
    """What still comes, until the socket ends."""
    found = []
    while (message := await asyncio.wait_for(ws.receive(), 5)).type == aiohttp.WSMsgType.TEXT:
        found.append(json.loads(message.data))
    return found
