"""The rows of the live screen and of talking with the room (contracts 10.3, 10.4, 14): xrandr, a window that writes
down what reaches it, the pictures themselves and the sound server are the proof."""
import asyncio
import json
import re
import time

from vpc.tests.data.desktop.seat import close_probe, open_probe, seat
from vpc.tests.data.screen import machine_aspects as aspects
from vpc.tests.data.screen.machine_delay import measure
from vpc.tests.data.screen.machine_viewer import Viewer
from vpc.tests.machines.case import Case, again, keep, until
from vpc.tests.machines.cases.overview import SERVER, act, rows, topic

_MONITOR = re.compile(r"\+(\*?)\S*\s+(\d+)/\d+x(\d+)/\d+\+(\d+)\+(\d+)\s+(\S+)")
_SINKS = "pactl list short source-outputs; echo ---; pactl list short sink-inputs"


async def _monitors(world) -> dict:
    return {row["id"]: row for row in await rows(world, "monitors")}


async def _monitors_proof(world, found) -> None:
    said = await seat(world, "xrandr --listmonitors")
    keep(world, "proof.json", {"the app": found, "xrandr": said})
    system = {name: (int(x), int(y), int(w), int(h), bool(main))
              for main, w, h, x, y, name in _MONITOR.findall(said)}
    assert {i: (r["x"], r["y"], r["w"], r["h"], r["primary"]) for i, r in found.items()} == system


async def _drain(ws) -> None:
    while (await ws.receive()).type.name not in ("CLOSE", "CLOSING", "CLOSED", "ERROR"):
        pass


async def _screen(world):
    monitors = sorted(await rows(world, "monitors"), key=lambda row: not row["primary"])
    await close_probe(world)
    await aspects.pictures(world, monitors)
    main = monitors[0]
    await open_probe(world)
    viewer = await Viewer.open(world, main["id"])
    # These steps take a minute and ask the phone nothing: unread, its socket would be cut.
    reading = asyncio.create_task(_drain(world.d.ws))
    try:
        await viewer.picture()
        await aspects.pointer(world, viewer, main)
        await aspects.keys(world, viewer)
        await aspects.dead_man(world, viewer)
        await aspects.clipboard(world, viewer)
        await aspects.sound(world, viewer)
    finally:
        reading.cancel()
        await asyncio.gather(reading, return_exceptions=True)
        await viewer.close()
    await again(world)              # anew: what the drain read is gone
    await measure(world, main["id"])
    await close_probe(world)
    await again(world)
    await aspects.lock(world, main)
    return monitors


async def _screen_proof(world, monitors) -> None:
    keep(world, "monitors.json", monitors)


async def _screen_back(world) -> None:
    await close_probe(world)
    await seat(world, f"{aspects.SOURCES} \"[('xkb', 'us')]\"; pkill -x pacat; true")


# ---- talking with the room: the sound card of the machine has a microphone and a loudspeaker

async def _talk(world) -> dict:
    ticket = (await act(world, "talk.open", {"rtc": False}))["ticket"]
    ws = await world.d.http.ws_connect(world.d.url("/ws/talk"), headers={"Origin": world.d.origin})
    await ws.send_json({"ticket": ticket})
    seen = {"states": [], "heard": 0}

    async def alive():
        seq = 0                             # what the page sends every second; `here` is only the agent's (a touch)
        while True:
            await ws.send_json({"t": "heard", "seq": seq, "lost": 0, "via": "relay"})
            seq += 50
            await asyncio.sleep(1)
    beat = asyncio.ensure_future(alive())

    async def listen(seconds: float, done=lambda: False) -> None:
        """Reads the line as the page does: states, the closing and the sound."""
        end = time.monotonic() + seconds
        while not done() and time.monotonic() < end:
            try:
                message = await ws.receive(max(0.05, end - time.monotonic()))
            except asyncio.TimeoutError:
                return
            if isinstance(message.data, bytes):
                seen["heard"] += 1
            elif isinstance(message.data, str):
                said = json.loads(message.data)
                if said["t"] == "state":
                    seen["states"].append(said)
                elif said["t"] == "closed":
                    seen["closed"] = said["reason"]
            else:
                return
    try:
        await listen(30, lambda: any(state["phase"] == "open" for state in seen["states"]))
        assert seen["states"] and seen["states"][-1]["phase"] == "open", f"the line never opened: {seen}"
        await listen(2)
        seen["while open"] = await seat(world, _SINKS)
        await ws.send_json({"t": "end"})
        await listen(20, lambda: "closed" in seen)
    finally:
        beat.cancel()
        await ws.close()
    return seen


async def _talk_proof(world, seen) -> None:
    async def quiet():
        return (await seat(world, _SINKS)).strip() == "---"
    await until("the microphone is closed again", quiet, 20, 1)
    keep(world, "talk.json", seen)
    recorded, _, played = seen["while open"].partition("---")
    assert recorded.strip() and played.strip(), f"no recording or no playback: {seen}"
    assert seen.get("closed") == "ended" and seen["heard"] > 10, seen


async def _talk_devices(world):
    before = await topic(world, "talk")
    speaker = before["speakers"][0]["ref"]
    await act(world, "talk.devices", {"mic": before["mics"][0]["ref"], "speaker": speaker})
    return before["mics"][0]["ref"], speaker


async def _talk_devices_proof(world, chosen) -> None:
    now = (await topic(world, "talk"))["chosen"]
    keep(world, "chosen.json", now)
    assert (now["mic"], now["speaker"]) == chosen, now


async def _talk_devices_back(world) -> None:
    await act(world, "talk.devices", {})


async def _talk_topic(world):
    return await topic(world, "talk")


async def _talk_topic_proof(world, found) -> None:
    said = await seat(world, "pactl list short sources; pactl list short sinks")
    keep(world, "proof.json", {"the app": found, "pactl": said})
    assert found["ready"] and found["mic"]["ref"] in said and found["speaker"]["ref"] in said, found


CASES = {
    "topic.monitors": Case(_monitors, _monitors_proof, None, dict(SERVER)),
    "screen.open": Case(_screen, _screen_proof, _screen_back, dict(SERVER)),
    "talk.open": Case(_talk, _talk_proof, None, dict(SERVER)),
    "talk.devices": Case(_talk_devices, _talk_devices_proof, _talk_devices_back, dict(SERVER)),
    "topic.talk": Case(_talk_topic, _talk_topic_proof, None, dict(SERVER)),
}
