"""The sockets of the loudspeaker and of the microphone during a conversation (contracts 14.6, `device`): pulled out or
plugged in, the sound server keeps the device's name and changes only its socket."""
import asyncio
import json

import pulsectl
import pytest
from test_dev_sound import port
from test_talk_area_world import ends, named, on_pc, to, until

from vpc.agent.context import VpcError
from vpc.agent.devices import talk as devices

NO = pulsectl.PulsePortAvailableEnum.no
# what happens -> (the device, its socket from then on)
CHANGES = {
    "speaker pulled out": ("speaker", port("analog-output-lineout", "Line Out", NO)),
    "headphones plugged in": ("speaker", port("analog-output-headphones", "Headphones")),
    "microphone pulled out": ("mic", port("analog-input-mic", "Microphone", NO)),
    "inner microphone takes over": ("mic", port("analog-input-internal", "Internal Microphone")),
}


def jacks(pc) -> dict:
    """The Jabra of the stand-in as a sound card with a line out and a microphone jack."""
    found = {"speaker": pc.room.speaker(), "mic": next(one for one in pc.room.sources if one.name == "jabra_in")}
    found["speaker"].port_active = port("analog-output-lineout", "Line Out")
    found["mic"].port_active = port("analog-input-mic", "Microphone")
    return found


def change(found, what):
    which, socket = CHANGES[what]
    found[which].port_active = socket


def tones(pc) -> list:
    return [one for one in pc.heard(3) if one["t"] == "tone"]


@pytest.mark.parametrize("what", CHANGES)
def test_a_socket_that_changes_ends_an_open_line(what, tmp_path, monkeypatch):
    @on_pc()
    async def run(pc):
        found = jacks(pc)
        ws = await pc.line()
        change(found, what)
        assert await ends(ws) == "device"
        assert (await pc.over(1))[0]["why"] == "device"
    run(tmp_path, monkeypatch)


@on_pc()
async def test_also_while_the_line_is_paused(pc):
    found = jacks(pc)
    ws = await pc.line()
    await to(ws, t="say", kind=0, message={"t": "state", "phase": "paused"})
    await until(ws, lambda said: said.get("phase") == "paused")
    change(found, "speaker pulled out")
    assert await ends(ws) == "device"


@on_pc()
async def test_no_tone_is_given_into_a_socket_that_has_changed(pc):
    found = jacks(pc)
    ws = await pc.line()
    change(found, "headphones plugged in")
    pc.room.turn(0.1, 0.1)
    await to(ws, t="say", kind=3, message={"t": "tone"})        # the next tone, before two looks have gone by
    assert await ends(ws) == "device"
    await pc.over(1)
    assert len(tones(pc)) == 1                                  # only the one of the opening was given
    assert pc.room.loud() == ([0.1, 0.1], False)                # and the headphones were not turned up


def test_a_tone_that_rang_while_the_socket_changed_does_not_count(tmp_path, monkeypatch):
    @on_pc()
    async def run(pc):
        found, louder = jacks(pc), devices.louder

        async def pulled(app, speaker):
            await louder(app, speaker)
            change(found, "speaker pulled out")                 # while the tone rings
        monkeypatch.setattr(devices, "louder", pulled)
        ws = await pc.open()
        await named(ws, "state")
        assert (await named(ws, "closed", 0.8))["reason"] == "device"       # at once, the microphone is open
    run(tmp_path, monkeypatch)


@pytest.mark.parametrize("what", ["headphones plugged in", "speaker pulled out"])
def test_a_line_that_comes_back_by_itself_after_a_change_ends(what, tmp_path, monkeypatch):
    @on_pc()
    async def run(pc):
        found = jacks(pc)
        ws = await pc.line()
        ws._writer.transport.abort()                            # the network
        await pc.over(1)
        change(found, what)
        ws = await pc.open(again=True)
        assert await ends(ws) == "device" and len(pc.configs()) == 1
        await (await pc.line()).close()                         # his tap: what is there now is taken
    run(tmp_path, monkeypatch)


@on_pc()
async def test_after_his_tap_an_older_line_is_not_compared(pc):
    found = jacks(pc)
    await (await pc.line()).close()
    await pc.over(1)
    change(found, "headphones plugged in")
    assert (await pc.b.req("talk.open", rtc=False))["ok"]       # his tap; its socket was lost on the way
    await (await pc.line(again=True)).close()
    assert len(pc.configs()) == 2


@pytest.mark.parametrize("bus", ["usb", "bluetooth"])
def test_a_plugged_device_that_went_while_the_line_was_cut_is_replaced_as_before(bus, tmp_path, monkeypatch):
    @on_pc()
    async def run(pc):
        pc.room.cards[1].proplist["device.bus"] = bus
        pc.room.default_source, pc.room.default_sink = "jabra_in", "jabra_out"      # chosen also when it is no USB one
        ws = await pc.line()
        ws._writer.transport.abort()
        await pc.over(1)
        pc.room.sinks.remove(pc.room.speaker())
        pc.room.sources.remove(next(one for one in pc.room.sources if one.name == "jabra_in"))
        await (await pc.line(again=True)).close()
        assert [(one["mic"], one["speaker"]) for one in pc.configs()] == [("jabra_in", "jabra_out"),
                                                                          ("mic", "out_analog")]
    run(tmp_path, monkeypatch)


@on_pc()
async def test_a_built_in_device_that_went_while_the_line_was_cut_ends_it(pc):
    """A sound server takes the source of a jack away when it switches the card's profile."""
    pc.room.cards[1].proplist["device.bus"] = "pci"             # no USB card: the default pair, the board's, is chosen
    ws = await pc.line()
    ws._writer.transport.abort()
    await pc.over(1)
    pc.room.sources = [one for one in pc.room.sources if one.name != "mic"]
    ws = await pc.open(again=True)
    assert await ends(ws) == "device" and len(pc.configs()) == 1


@on_pc()
async def test_a_device_that_went_while_nothing_recorded_ends_the_line_at_the_next_tone(pc):
    """A microphone of its own, pulled while paused: the program has no stream on it that could tell."""
    ws = await pc.line()
    await to(ws, t="say", kind=0, message={"t": "state", "phase": "paused"})
    await until(ws, lambda said: said.get("phase") == "paused")
    pc.room.sources = [one for one in pc.room.sources if one.name != "jabra_in"]
    await to(ws, t="say", kind=3, message={"t": "tone"})        # `resume`: the program asks for the tone
    assert await ends(ws) == "device"


@pytest.mark.parametrize("silent", ["at the start", "at the comparison"])
def test_a_look_without_an_answer_does_not_lose_a_change(silent, tmp_path, monkeypatch):
    @on_pc()
    async def run(pc):
        found, look, fails = jacks(pc), devices.look, [True] if silent == "at the start" else []

        async def once(mic, speaker):
            if fails and fails.pop():
                raise VpcError("failed", "The sound system did not answer.")
            return await look(mic, speaker)
        monkeypatch.setattr(devices, "look", once)
        ws = await pc.line()
        ws._writer.transport.abort()
        await pc.over(1)
        change(found, "headphones plugged in")
        answer = await pc.b.req("talk.open", rtc=False, again=True)
        if silent == "at the comparison":                       # the sound server's next answer does not come
            connect = pc.room.connect

            def busy(timeout=None):
                pc.room.connect = connect
                raise pulsectl.PulseError("busy")
            pc.room.connect = busy
        ws = await pc.w.socket("/ws/talk")
        await ws.send_str(json.dumps(answer["data"]))
        assert await ends(ws) == "device" and len(tones(pc)) == 1      # no tone for the second line
    run(tmp_path, monkeypatch)


@on_pc()
async def test_a_socket_that_is_named_late_ends_nothing_and_counts_from_then_on(pc):
    speaker = pc.room.speaker()
    speaker.port_active = None
    ws = await pc.line()
    speaker.port_active = port("analog-output-lineout", "Line Out")
    await asyncio.sleep(2.5)
    assert not pc.events("talk_close")
    speaker.port_active = None                                  # one that loses its name has changed
    assert await ends(ws) == "device"


def test_one_look_without_an_answer_at_the_start_ends_nothing(tmp_path, monkeypatch):
    @on_pc()
    async def run(pc):
        look, fails = devices.look, [True]

        async def once(mic, speaker):
            if fails and fails.pop():
                raise VpcError("failed", "The sound system did not answer.")
            return await look(mic, speaker)
        monkeypatch.setattr(devices, "look", once)              # the first look is the one that notes the sockets
        ws = await pc.line()
        ws._writer.transport.abort()                            # nor does the next line compare with nothing
        await pc.over(1)
        await (await pc.line(again=True)).close()
        assert len(pc.configs()) == 2
    run(tmp_path, monkeypatch)


@pytest.mark.parametrize("what", ["a device without sockets", "one odd look"])
def test_what_does_not_end_a_line(what, tmp_path, monkeypatch):
    @on_pc()
    async def run(pc):
        if what == "a device without sockets":                  # as some of Bluetooth
            pc.room.speaker().port_active = None
        ws = await pc.line()
        await named(ws, "volume")
        if what == "one odd look":                              # a sound server that flickers
            look, odd = devices.look, [True]

            async def flickers(mic, speaker):
                found = await look(mic, speaker)
                return found | {"sockets": None} if odd and odd.pop() else found
            monkeypatch.setattr(devices, "look", flickers)
        await asyncio.sleep(2.5)
        assert not pc.events("talk_close")
        await ws.close()
    run(tmp_path, monkeypatch)
