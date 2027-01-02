"""The screen in the agent (contracts 14.1, 14.4, 10.3 `screen.open`, 10.4 `monitors`): who gets a child, what it is
told, what of its words reaches app, core and audit log, and that nothing of it stays."""
import asyncio
import json
import os
import struct

import aiohttp
import httpx
from test_agent_core_world import eventually
from test_screen_agent_world import MERCY, WANTS, on_desk, rest, to, watch

from vpc.agent.areas import screen
from vpc.screen import main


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


@on_desk()
async def test_a_desktop_that_answers_nonsense_for_a_moment_keeps_the_monitors(w, desk, b):
    assert (await b.ask("sub", topic="monitors", args={}))["ok"]
    assert len((await b.kind("ev"))["data"]["rows"]) == 3
    desk.answers("busctl", "no json")
    await b.nothing(lambda m: m["t"] == "ev")
    less = json.loads(json.dumps(MERCY))
    del less["data"][2][0]
    desk.answers("busctl", json.dumps(less))                        # the topic has not died of it
    assert len((await b.kind("ev"))["data"]["rows"]) == 2


@on_desk(env={"PATH": "", "XDG_SESSION_TYPE": "x11", "DISPLAY": ":7"})
async def test_an_x_session_shows_what_xrandr_lists_with_the_names_of_gnome(w, desk, b):
    w.app.config["env"]["PATH"] = desk.config["env"]["PATH"]
    girni = json.loads(json.dumps(MERCY).replace("DP-4", "DP-3"))
    desk.answers("busctl", json.dumps(girni))
    assert [(row["id"], row["name"]) for row in await screen.monitors(w.app.ctx)] == [("DP-3", "Samsung")]
    desk.answers("busctl", None)
    assert [(row["id"], row["name"]) for row in await screen.monitors(w.app.ctx)] == [("DP-3", "DP-3")]
    w.app.config["env"] |= {"XDG_SESSION_TYPE": "", "WAYLAND_DISPLAY": ""}      # a desktop that names only its DISPLAY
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
    refused = await b.req("screen.open", monitor="DP-4", **WANTS)
    assert refused["code"] == "not_supported" and refused["msg"].startswith("Nobody is logged in")
    ws = await w.socket("/ws/screen")
    await ws.send_str(json.dumps(ticket))
    assert [one["code"] for one in await rest(ws)] == ["not_supported"] and not desk.heard()


def test_what_a_child_that_reads_slowly_is_told():
    """The app and Face Guard speak to it at the same time, and a long paste in another script stays one line that the
    child takes."""
    count = "import sys,time\ntime.sleep(0.5)\nprint([len(line) for line in sys.stdin.buffer])"
    says = [{"t": "paste", "s": "\u0c95" * 700_000}, {"t": "text", "s": "x" * 900_000}, {"t": "hold", "on": True},
            {"t": "text", "s": "\udcff"}]                           # half a letter, which JSON lets through

    async def run():
        pipe = asyncio.subprocess.PIPE
        proc = await asyncio.create_subprocess_exec("/usr/bin/python3", "-c", count, stdin=pipe, stdout=pipe)
        child = screen.Child(None, None, proc, False, "m")
        await asyncio.gather(*map(child.tell, says))
        proc.stdin.close()
        sizes = json.loads((await asyncio.wait_for(proc.communicate(), 10))[0])
        assert len(sizes) == 4 and max(sizes) < main.LONGEST
    asyncio.run(run())
