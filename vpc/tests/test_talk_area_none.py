"""A PC without a microphone and loudspeaker has talking switched off, and that is all (the owner's order): the topic
says why, so the app shows the button grey with one line, `talk.open` is refused and no sound device is opened."""
from test_talk_area_world import on_pc
from test_talk_devices import device


@on_pc()
async def test_a_pc_without_a_sound_device_has_talking_off_and_none_is_opened(pc):
    # what the sound server makes up on a PC without a sound card
    pc.room.sinks, pc.room.sources = [device("auto_null", 0, [1], 0xFFFFFFFF)], []
    assert (await pc.b.ask("sub", topic="talk", args={}))["ok"]
    data = (await pc.b.kind("ev"))["data"]
    assert (data["ready"], data["why"], data["mic"], data["speaker"]) == (False, "none", None, None)
    refused = await pc.b.req("talk.open", rtc=False)
    assert (refused["code"], refused["msg"]) == ("not_supported", "mercy has no microphone and speaker.")
    # the capability is of the sound program alone (contracts 14.6): without it the button would be gone, not grey
    assert (await pc.w.app.dispatch.ask_caps())["talk"] is True
    assert not pc.heard() and not pc.room.done and not pc.events("talk_open")
