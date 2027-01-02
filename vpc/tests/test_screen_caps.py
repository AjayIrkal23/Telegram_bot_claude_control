"""What the PC says it can do for the screen (contracts 10, `caps`)."""
import asyncio
import subprocess

import pytest
from test_agent_core_world import World
from test_screen_agent_world import Desk

from vpc.agent.areas import screen

# what the direct path needs, asked of this PC and not of the code under test: not every PC has all of it
PARTS = ("import gi\nfor name in ('Gst', 'GstWebRTC', 'GstSdp'): gi.require_version(name, '1.0')\n"
         "from gi.repository import Gst, GstSdp, GstWebRTC\nGst.init(None)\n"
         "parts = 'webrtcbin nicesrc dtlssrtpdec sctpenc'.split()\n"
         "raise SystemExit(not all(map(Gst.ElementFactory.find, parts)))")
DIRECT = subprocess.run(["/usr/bin/python3", "-I", "-c", PARTS], capture_output=True).returncode == 0


@pytest.mark.parametrize("env,found", [
    ({"XDG_SESSION_TYPE": "wayland"}, {"mutter": True, "x11": False}),
    ({"XDG_SESSION_TYPE": "x11", "DISPLAY": ":0"}, {"mutter": False, "x11": True}),
    ({"XDG_SESSION_TYPE": "tty", "DISPLAY": "", "WAYLAND_DISPLAY": ""}, {"mutter": False, "x11": False})])
def test_caps(tmp_path, env, found):
    desk = Desk(tmp_path)
    if env["XDG_SESSION_TYPE"] == "tty":
        desk.answers("busctl", None)

    async def run():
        async with World(areas={"screen": screen}, env=desk.config["env"] | env) as w:
            await asyncio.wait_for(screen._direct[w.app], 30)       # the first look loads GStreamer
            assert await screen.caps(w.app.ctx) == found | {"rtc": DIRECT}
    asyncio.run(run())
