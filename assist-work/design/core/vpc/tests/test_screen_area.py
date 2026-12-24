"""The screen in the agent (contracts 14.1, 14.4, 10.3 `screen.open`, 10.4 `monitors`): who gets a child, what it is
told, what of its words reaches app, core and audit log, and that nothing of it stays."""
import asyncio
import json
import os
import struct
from pathlib import Path

import aiohttp
import httpx
import pytest
from test_agent_core_world import World, eventually

import face_guard
from vpc.agent.areas import screen
from vpc.screen.monitors import from_mutter, from_xrandr, refresh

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


# ---- monitors

def test_rows_of_mercy():
    rows = from_mutter(MERCY["data"])
    assert rows == [{"id": "HDMI-3", "name": "TCL", "x": 0, "y": 0, "w": 1920, "h": 1080, "primary": False},
                    {"id": "DP-4", "name": "Samsung", "x": 1920, "y": 0, "w": 1920, "h": 1080, "primary": True},
                    {"id": "HDMI-2", "name": "LG", "x": 3840, "y": 0, "w": 1920, "h": 1080, "primary": False}]


def test_how_often_a_monitor_changes():
    """`31/1` on a monitor with 30 pictures a second, as 4K over an old cable, would give no picture at all."""
    assert refresh(MERCY["data"], "DP-4") == 60 and refresh(MERCY["data"], "DP-9") == 30
    slow = (1, [(("X", "", "", ""), [("m", 3840, 2160, 29.97, 1.0, [], {"is-current": True})], {})], [], {})
    assert refresh(slow, "X") == 29


def test_rows_of_girni_without_the_outputs_of_its_board():
    assert from_xrandr(GIRNI) == [{"id": "DP-3", "name": "DP-3", "x": 0, "y": 0, "w": 1920, "h": 1080, "primary": True}]
    assert from_xrandr("Monitors: 0\n") == []


def test_rows_with_scale_turned_and_twice_the_same():
    """What `gi` has unpacked already, as the child gets it."""
    def monitor(name, wide, high):
        return (name, "DEL", "U2720Q", "1"), [("m", wide, high, 60.0, 2.0, [], {"is-current": True})], {}
    rows = from_mutter((1, [monitor("DP-1", 3840, 2160), monitor("DP-2", 1920, 1080)],
                        [(0, 0, 2.0, 0, True, [("DP-1", "DEL", "U2720Q", "1")], {}),
                         (1920, 0, 1.0, 1, False, [("DP-2", "DEL", "U2720Q", "1")], {})], {"layout-mode": 1}))
    assert [(row["name"], row["w"], row["h"]) for row in rows] == [("Dell (DP-1)", 1920, 1080),
                                                                   ("Dell (DP-2)", 1080, 1920)]


@on_desk()
async def test_the_topic_monitors(w, desk, b):
    assert (await b.ask("sub", topic="monitors", args={}))["ok"]
    assert [row["name"] for row in (await b.kind("ev"))["data"]["rows"]] == ["TCL", "Samsung", "LG"]
    await b.nothing(lambda m: m["t"] == "ev")                       # nothing changes, nothing is said
    less = json.loads(json.dumps(MERCY))
    del less["data"][2][0]
    desk.answers("busctl", json.dumps(less))
    assert [row["name"] for row in (await b.kind("ev"))["data"]["rows"]] == ["TCL", "Samsung"]
    desk.answers("busctl", None)                                    # logged out
    assert (await b.kind("ev"))["data"] == {"rows": []}


@on_desk(env={"PATH": "", "XDG_SESSION_TYPE": "x11", "DISPLAY": ":7"})
async def test_an_x_session_shows_what_xrandr_lists_with_the_names_of_gnome(w, desk, b):
    w.app.config["env"]["PATH"] = desk.config["env"]["PATH"]
    girni = json.loads(json.dumps(MERCY).replace("DP-4", "DP-3"))
    desk.answers("busctl", json.dumps(girni))
    assert [(row["id"], row["name"]) for row in await screen.monitors(w.app.ctx)] == [("DP-3", "Samsung")]
    desk.answers("busctl", None)
    assert [(row["id"], row["name"]) for row in await screen.monitors(w.app.ctx)] == [("DP-3", "DP-3")]
    await watch(w, b, "DP-3")
    assert desk.heard("config")[0]["backend"] == "x11"


# ---- one viewer

@on_desk()
async def test_open_starts_a_child_and_passes_both_ways(w, desk, b):
    ws = await watch(w, b)
    config, = desk.heard("config")
    assert {name: config[name] for name in WANTS} == WANTS and config["monitor"] == "DP-4"
    assert (config["backend"], config["hold"], config["view_only"], config["notice"]) == ("mutter", False, False, False)
    assert config["env"]["NO_AT_BRIDGE"] == "1" and config["env"]["CUDA_DEVICE_ORDER"] == "PCI_BUS_ID"
    await to(ws, t="mv", x=0.5, y=0.25)
    await ws.send_str('{"t": "text",\n "s": "two\\nlines é"}')      # one message stays one line
    for odd in ("", "[]", "x", "[" * 5000, "7"):
        await ws.send_str(odd)
    await ws.send_bytes(b"{}")
    await to(ws, t="picture", bytes=300_000)
    message = await asyncio.wait_for(ws.receive(), 5)
    assert message.type == aiohttp.WSMsgType.BINARY and message.data[:12] == struct.pack("<BBHII", 1, 1, 0, 7, 40)
    assert len(message.data) == 300_012
    assert desk.heard("mv", "text") == [{"t": "mv", "x": 0.5, "y": 0.25}, {"t": "text", "s": "two\nlines é"}]
    await ws.close()
    await eventually(lambda: desk.heard("SIGTERM"))
    await eventually(lambda: [line["ev"] for line in w.root.lines()][-2:] == ["screen_open", "screen_close"])
    assert w.root.lines()[-1]["detail"] == w.root.lines()[-2]["detail"] == {"monitor": "DP-4"}


@on_desk()
async def test_a_monitor_that_is_not_there(w, desk, b):
    assert (await b.req("screen.open", monitor="DP-9", **WANTS))["code"] == "not_found"
    assert (await b.req("screen.open", monitor="--help", **WANTS))["code"] == "not_found"
    assert not desk.heard()


@on_desk()
async def test_a_shared_pc_opens_for_looking_only_and_with_its_notice(w, desk, b):
    w.app.root.hello["switches"] = {"screen_view_first": True, "screen_notice": True}
    await watch(w, b)
    config, = desk.heard("config")
    assert config["view_only"] is True and config["notice"] is True


@on_desk()
async def test_pause_and_resume_reach_the_core(w, desk, b):
    """What the child says counts, because on the direct path only the child hears the app."""
    ws = await watch(w, b)
    assert w.app.ctx.active("screen") == 1
    await to(ws, t="say", kind=3, message={"t": "pause"})
    await eventually(lambda: w.app.ctx.active("screen") == 0)
    await to(ws, t="say", kind=3, message={"t": "resume"})
    await eventually(lambda: w.app.ctx.active("screen") == 1)


@on_desk()
async def test_who_has_the_pointer_goes_to_the_child_and_back(w, desk, b):
    ws = await watch(w, b)
    assert desk.heard("config")[0]["captured"] is None              # no bus here: nobody knows
    await to(ws, t="say", kind=3, message={"t": "freed"})
    await eventually(lambda: screen._capture[w.app].state is False)
    await watch(w, b)
    assert desk.heard("config")[1]["captured"] is False


@on_desk()
async def test_listening_leaves_one_line(w, desk, b):
    ws = await watch(w, b)
    for on in (True, False):
        await to(ws, t="say", kind=3, message={"t": "audio", "on": on})
    await to(ws, t="say", kind=0, message={"t": "pointer", "x": 0.1, "y": 0.2})
    assert json.loads((await ws.receive()).data) == {"t": "pointer", "x": 0.1, "y": 0.2}     # type 3 is not for the app
    await eventually(lambda: [line for line in w.root.lines() if line["ev"] == "listen"])
    assert [line["detail"] for line in w.root.lines() if line["ev"] == "listen"] == [{"monitor": "DP-4"}]


@on_desk()
async def test_face_guard_holds_the_input(w, desk, b):
    desk.guard = "locked"
    ws = await watch(w, b)
    assert desk.heard("config")[0]["hold"] is True
    await to(ws, t="hold", on=False)                                # the app cannot lift it
    await to(ws, t="release")
    await eventually(lambda: desk.heard("release"))
    assert not desk.heard("hold")
    desk.guard = asyncio.TimeoutError()                             # no answer: it stays as it was
    await asyncio.sleep(0.2)
    assert not desk.heard("hold")
    for state in ("absent", "locked", httpx.ConnectError("gone")):
        desk.guard, before = state, len(desk.heard("hold"))
        await eventually(lambda before=before: len(desk.heard("hold")) > before)
    assert [one["on"] for one in desk.heard("hold")] == [False, True, False]


@on_desk()
async def test_a_silent_face_guard_holds_from_the_start(w, desk, b):
    desk.guard = httpx.ReadTimeout("slow")
    await watch(w, b)
    assert desk.heard("config")[0]["hold"] is True


@on_desk()
async def test_a_lock_ends_the_child(w, desk, b):
    ws = await watch(w, b)
    w.root.unlocked.clear()
    w.root.event("lock_all")
    assert await rest(ws) == [] and ws.close_code == 4001
    assert desk.heard("SIGTERM")


@on_desk(deaf=True)
async def test_a_child_that_does_not_end_by_itself(w, desk, b):
    ws = await watch(w, b)
    pid = desk.heard("config")[0]["pid"]
    await ws.close()
    await eventually(lambda: desk.heard("SIGTERM"))
    assert os.path.exists(f"/proc/{pid}")
    await eventually(lambda: not os.path.exists(f"/proc/{pid}"), 4)


@on_desk()
async def test_a_lost_connection_ends_the_child(w, desk, b):
    ws = await watch(w, b)
    ws._writer.transport.abort()
    await eventually(lambda: desk.heard("SIGTERM") and w.app.ctx.active("screen") == 0)


@on_desk()
async def test_a_child_that_dies(w, desk, b):
    ws = await watch(w, b)
    await to(ws, t="die")
    assert [(one["t"], one.get("code"), one.get("reason")) for one in await rest(ws)] == [
        ("error", "failed", None), ("closed", None, "stopped")]
    ws = await watch(w, b)
    await to(ws, t="say", kind=0, message={"t": "closed", "reason": "locked"})
    assert json.loads((await ws.receive()).data) == {"t": "closed", "reason": "locked"}
    await to(ws, t="die")
    assert await rest(ws) == []                                     # it has said why already


@on_desk()
async def test_a_child_that_sends_too_much(w, desk, b):
    w.app.config["screen_cmd"] = ["/usr/bin/python3", "-c", "import os,struct;os.write(1,struct.pack('>IB',2**31,1));"
                                                            "input();input()"]
    answer = await b.req("screen.open", monitor="DP-4", **WANTS)
    ws = await w.socket("/ws/screen")
    await ws.send_str(json.dumps(answer["data"]))
    assert [one["code"] for one in await rest(ws)] == ["failed"]


@on_desk()
async def test_at_most_four(w, desk, b):
    open_ones = [await watch(w, b, monitor) for monitor in ("DP-4", "HDMI-2", "HDMI-3", "DP-4")]
    assert (await b.req("screen.open", monitor="DP-4", **WANTS))["code"] == "busy"
    await open_ones[0].close()
    await eventually(lambda: w.app.ctx.active("screen") == 3)
    tickets = [(await b.req("screen.open", monitor="DP-4", **WANTS))["data"] for _ in range(2)]     # both allowed now
    sockets = [await w.socket("/ws/screen") for _ in tickets]
    for ws, ticket in zip(sockets, tickets):
        await ws.send_str(json.dumps(ticket))
    firsts = [json.loads((await ws.receive()).data) for ws in sockets]
    assert sorted(one["t"] for one in firsts) == ["error", "video"]
    assert next(one for one in firsts if one["t"] == "error")["code"] == "busy"


@on_desk()
async def test_nobody_logged_in_any_more(w, desk, b):
    ticket = (await b.req("screen.open", monitor="DP-4", **WANTS))["data"]
    desk.answers("busctl", None)
    ws = await w.socket("/ws/screen")
    await ws.send_str(json.dumps(ticket))
    assert [one["code"] for one in await rest(ws)] == ["not_supported"] and not desk.heard()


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
            for _ in range(50):                                     # the first look loads GStreamer
                caps = await screen.caps(w.app.ctx)
                if caps["rtc"]:
                    break
            assert caps == found | {"rtc": True}
    asyncio.run(run())
