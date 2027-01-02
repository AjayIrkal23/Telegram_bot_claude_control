"""Talking with the room in the agent (contracts 14.6, 10.3 `talk.open`, 10.4 `talk`): who may, what the sound program
is told, what passes both ways, the volume, and that only one talks."""
import asyncio
import json

import aiohttp
from test_agent_core_world import eventually
from test_talk_area_world import ends, named, on_pc, rest, to, until
from test_talk_devices import device

from vpc.agent.devices import talk as devices


@on_pc()
async def test_open_starts_the_program_and_leaves_two_lines(pc):
    ws = await pc.open(name="  Aj\x07ay\n ")
    state = await named(ws, "state")
    assert state["phase"] == "open" and state["room"] == "on"
    assert pc.configs() == [{"pc": "mercy", "name": "Ajay", "mic": "jabra_in", "speaker": "jabra_out", "rtc": False,
                             "muted": False}]
    assert pc.heard("config")[0]["kind"] == 0 and pc.heard("config")[0]["display"] == ":99"
    assert await named(ws, "volume") == {"t": "volume", "value": 0.5, "muted": False}
    await eventually(lambda: pc.events("talk_open"))
    await ws.close()
    closed, = await pc.over(1)
    assert pc.events("talk_open") == [{}] and closed["why"] == "ended" and closed["seconds"] in (0, 1)
    assert pc.heard("SIGTERM")


@on_pc()
async def test_the_name_is_the_last_one_and_at_first_that_of_the_device(pc):
    for given in ({}, {"name": "Ajay"}, {}, {"name": "  "}):
        await (await pc.line(**given)).close()
    assert [config["name"] for config in pc.configs()] == ["Ajay's phone", "Ajay", "Ajay", "Ajay"]


@on_pc()
async def test_what_passes_both_ways(pc):
    ws = await pc.line()
    await ws.send_bytes(b"\x04\x01\x00\x00voice")
    await ws.send_bytes(b"x" * 5000)                    # longer than any voice message: not passed on
    for odd in ("", "[]", "x", "[" * 5000):
        await ws.send_str(odd)
    await to(ws, t="heard", seq=1, lost=0, via="relay")
    await to(ws, t="here")
    await to(ws, t="volume", value=0.7)
    await to(ws, t="say", kind=2, message="back")
    message = await asyncio.wait_for(until_binary(ws), 5)
    assert message == b'"back"'
    await eventually(lambda: [one for one in pc.heard(0) if one["t"] == "say"])
    assert [(one["bytes"], one["head"]) for one in pc.heard(2)] == [(9, "04010000")]
    assert [one["t"] for one in pc.heard(0)] == ["heard", "say"]        # `here` and `volume` stay in the agent


async def until_binary(ws) -> bytes:
    while (message := await ws.receive()).type != aiohttp.WSMsgType.BINARY:
        pass
    return message.data


@on_pc()
async def test_without_devices_or_unlock_nothing_opens(pc):
    speakers, pc.room.sinks = pc.room.sinks, [device("auto_null", 0, [1], 0xFFFFFFFF)]
    refused = await pc.b.req("talk.open", rtc=False)
    assert (refused["code"], refused["msg"]) == ("not_supported", "mercy has no speaker.")
    mics, pc.room.sources = pc.room.sources, []
    assert (await pc.b.req("talk.open", rtc=False))["msg"] == "mercy has no microphone and speaker."
    pc.room.sinks = speakers
    assert (await pc.b.req("talk.open", rtc=False))["msg"] == "mercy has no microphone."
    pc.room.sources = mics
    locked = await pc.w.browser("laptop")
    assert (await locked.req("talk.open", rtc=False))["code"] == "locked"
    assert not pc.heard() and not pc.events("talk_open")


@on_pc(env={"DISPLAY": ""})
async def test_without_a_desktop_nothing_opens(pc):
    refused = await pc.b.req("talk.open", rtc=False)
    assert (refused["code"], refused["msg"]) == ("not_supported",
                                                 "Nobody is logged in at mercy, so there is no desktop.")


@on_pc()
async def test_a_device_that_goes_between_the_ticket_and_the_socket(pc):
    answer = await pc.b.req("talk.open", rtc=False)
    pc.room.sources = []
    ws = await pc.w.socket("/ws/talk")
    await ws.send_str(json.dumps(answer["data"]))
    assert [(one["t"], one.get("code")) for one in await rest(ws)] == [("error", "not_supported")]
    assert not pc.heard()


@on_pc()
async def test_only_one_device_talks(pc):
    other = await pc.w.browser("laptop", unlocked=True)
    early = await other.req("talk.open", rtc=False)             # allowed while the line was free
    ws = await pc.line()
    refused = await other.req("talk.open", rtc=False)
    assert (refused["code"], refused["msg"]) == ("busy", "The line to mercy is in use.")
    assert abs(refused["extra"]["since"] - pc.w.app.clock.now()) < 5
    late = await pc.w.socket("/ws/talk")
    await late.send_str(json.dumps(early["data"]))
    assert [(one["t"], one.get("code")) for one in await rest(late)] == [("error", "busy")]
    assert len(pc.configs()) == 1
    await ws.close()
    await pc.over(1)
    await (await pc.line(other)).close()


@on_pc()
async def test_the_same_device_ends_its_old_line_and_gets_the_volume_back_first(pc):
    pc.room.turn(0.1, 0.1)
    old = await pc.line()
    new = await pc.line()
    assert await ends(old) == "moved"
    assert [one["why"] for one in await pc.over(1)] == ["moved"]
    assert pc.room.loud() == ([0.4, 0.4], False)        # the new line has rung its tone
    await new.close()
    await pc.over(2)
    assert pc.room.loud() == ([0.1, 0.1], False) and len(pc.configs()) == 2


@on_pc()
async def test_five_at_once_give_one_conversation(pc):
    tickets = [(await pc.b.req("talk.open", rtc=False))["data"] for _ in range(5)]
    sockets = [await pc.w.socket("/ws/talk") for _ in tickets]
    for ws, ticket in zip(sockets, tickets):
        await ws.send_str(json.dumps(ticket))
    firsts = await asyncio.gather(*(until(ws, lambda said: said["t"] in ("state", "closed")) for ws in sockets))
    assert sorted(one["t"] for one in firsts) == ["closed"] * 4 + ["state"]
    assert {one["reason"] for one in firsts if one["t"] == "closed"} == {"moved"}
    assert len(pc.events("talk_open")) - len(pc.events("talk_close")) == 1


# ---- the topic and what this PC has

@on_pc()
async def test_the_topic_follows_the_devices_and_the_line(pc):
    speakers, pc.room.sinks = pc.room.sinks, []
    assert (await pc.b.ask("sub", topic="talk", args={}))["ok"]
    data = (await pc.b.kind("ev"))["data"]
    assert (data["ready"], data["why"], data["since"], data["by"]) == (False, "no_speaker", None, None)
    pc.room.sinks = speakers                            # plugged in
    data = (await pc.b.kind("ev", 2))["data"]
    assert data["ready"] and data["speaker"] == {"ref": "jabra_out", "name": "Jabra Speaker"}
    ws = await pc.line()
    data = (await pc.b.until(lambda m: m["t"] == "ev" and m["data"]["by"], 3))["data"]
    assert data["by"] == "phone" and abs(data["since"] - pc.w.app.clock.now()) < 5
    await ws.close()
    await pc.b.until(lambda m: m["t"] == "ev" and m["data"]["by"] is None and m["data"]["since"] is None, 3)


@on_pc()
async def test_the_choice_of_devices_is_saved(pc):
    assert (await pc.b.req("talk.devices", mic="mic", speaker="out_analog"))["ok"]
    assert (await pc.b.req("talk.devices", mic="nothing"))["code"] == "not_found"
    assert pc.w.app.state["talk"] == {"mic": "mic", "speaker": "out_analog"}
    await (await pc.line()).close()
    assert (pc.configs()[0]["mic"], pc.configs()[0]["speaker"]) == ("mic", "out_analog")


@on_pc()
async def test_the_capability_says_whether_the_parts_are_there(pc):
    assert (await pc.w.app.dispatch.ask_caps())["talk"] is True


def test_a_pc_without_the_parts_has_no_talk(tmp_path, monkeypatch):
    monkeypatch.setenv("TALK_PARTS", "no")

    @on_pc()
    async def run(pc):
        assert (await pc.w.app.dispatch.ask_caps())["talk"] is False
        assert (await pc.b.req("talk.open", rtc=False))["code"] == "not_supported"
    run(tmp_path, monkeypatch)


# ---- the volume and the voice

@on_pc()
async def test_the_volume_is_loud_enough_for_the_line_and_goes_back(pc):
    pc.room.turn(0.1, 0.1)
    pc.room.speaker().mute = 1
    ws = await pc.line()
    assert pc.room.loud() == ([0.4, 0.4], False)
    assert await named(ws, "volume") == {"t": "volume", "value": 0.4, "muted": False}
    await to(ws, t="volume", value=0.9)
    assert await named(ws, "volume") == {"t": "volume", "value": 0.9, "muted": False}
    for odd in (True, "1", None, 10**400, float("nan")):
        await to(ws, t="volume", value=odd)
    pc.room.speaker().mute = 1                          # at the PC
    assert await named(ws, "volume") == {"t": "volume", "value": 0.9, "muted": True}
    await to(ws, t="say", kind=3, message={"t": "tone"})        # the next tone
    assert await named(ws, "volume") == {"t": "volume", "value": 0.9, "muted": False}
    await ws.close()
    await pc.over(1)
    assert pc.room.loud() == ([0.1, 0.1], True)


@on_pc()
async def test_the_microphone_muted_in_the_settings_is_told_to_the_program(pc):
    pc.room.sources[1].mute = 1
    ws = await pc.line()
    await eventually(lambda: [one for one in pc.heard(3) if one["t"] == "mic"])
    pc.room.sources[1].mute = 0
    await eventually(lambda: [one["muted"] for one in pc.heard(3) if one["t"] == "mic"] == [True, False])
    assert pc.room.sources[1].mute == 0 and not [done for done in pc.room.done if done[1] == "jabra_in"]
    await ws.close()


@on_pc()
async def test_no_tone_is_promised_when_the_speaker_cannot_be_made_ready(pc):
    async def gone(app, speaker):
        raise devices.VpcError("not_found", "gone")
    kept, devices.louder = devices.louder, gone
    try:
        ws = await pc.open()
        await eventually(lambda: pc.configs())
        await asyncio.sleep(0.3)
        assert not [one for one in pc.heard(3) if one["t"] == "tone"]
        await ws.close()
    finally:
        devices.louder = kept


@on_pc()
async def test_a_browser_that_does_not_read_gets_little_voice_and_all_text(pc):
    ws = await pc.line()
    ws._writer.transport.pause_reading()
    await to(ws, t="flood", n=2000, size=1000)
    mine, = pc.w.app.sockets.open
    await asyncio.sleep(1)
    assert mine.ws._req.transport.get_write_buffer_size() < 4000 + 1100 + 2000
    ws._writer.transport.resume_reading()
    heard, voice = [], 0
    while not heard or heard[-1] != "flooded":
        message = await asyncio.wait_for(ws.receive(), 5)
        if message.type == aiohttp.WSMsgType.BINARY:
            voice += len(message.data)
        else:
            heard.append(json.loads(message.data)["t"])
    assert heard.count("heard") == 20 and 0 < voice < 1_000_000
    await ws.close()
    assert await rest(ws) == []
