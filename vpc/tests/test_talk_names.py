"""The names that all parts of the talk with a PC share (contracts 5.1, 8, 10.3, 10.4, 14.6, 16): the two actions, the
topic, the two lines of the activity log, the address of its socket, and what the setup has to bring."""
import asyncio
import json
from pathlib import Path

import pytest
from test_agent_core_world import World

from vpc.common import registry
from vpc.common.protocol import VpcError
from vpc.tests.fixtures.rootlab import browser, lab, scenario, telegram  # noqa: F401

INSTALL = Path.home() / ".claude/runs/20261223-virtual-pc/spec/install.md"


@pytest.mark.parametrize("action_id, title, args, log", [
    ("talk.open", "Talk with the room", {"name": "str(40)?", "rtc": "bool", "again": "bool?"}, False),
    ("talk.devices", "Devices for talking", {"mic": "str(255)?", "speaker": "str(255)?"}, True)])
def test_both_actions_need_the_unlock_on_every_pc(action_id, title, args, log):
    entry = registry.load()[action_id]
    assert [entry[key] for key in ("title", "args", "by", "panel", "needs", "log")] == \
        [title, args, "A", "sound", ["talk"], log]        # talk.open has lines of its own
    assert registry.level_for(action_id, False) == registry.level_for(action_id, True) == "U"


@pytest.mark.parametrize("action_id, args, why", [
    ("talk.open", {}, "rtc is missing"),
    ("talk.open", {"rtc": True, "name": "a" * 41}, "name: text of at most 40"),
    ("talk.open", {"rtc": True, "volume": 1}, "unknown argument: volume"),
    ("talk.devices", {"mic": "a" * 256}, "mic: text of at most 255"),
    ("talk.devices", {"speaker": "x", "camera": "x"}, "unknown argument: camera")])
def test_unknown_missing_and_too_long_arguments_are_refused(action_id, args, why):
    with pytest.raises(ValueError, match=why):
        registry.validate(action_id, args)


def test_the_topic_is_shown_without_the_unlock():
    assert registry.TOPICS["talk"] == "L"


@scenario
async def test_vpc_root_writes_both_lines_of_a_conversation_and_no_other_word(lab):
    async with lab() as it:
        phone = await it.ready()
        await it.op("log", sid=phone.sid, ev="talk_open", detail={})
        await it.op("log", sid=phone.sid, ev="talk_close", detail={"seconds": 133, "why": "ended_here"})
        for ev in ("talk", "talk_start", "talk_closed"):
            with pytest.raises(VpcError):
                await it.op("log", sid=phone.sid, ev=ev, detail={})
        assert [(line["ev"], line["device"], line["detail"]) for line in it.audit() if "talk" in line["ev"]] == [
            ("talk_open", phone.device, {}), ("talk_close", phone.device, {"seconds": 133, "why": "ended_here"})]


def test_the_agent_opens_the_socket_of_the_conversation_to_its_ticket():
    async def open_(ctx, args):
        return {"ticket": ctx.ticket("talk", {"phase": "ringing"})}

    async def serve(ctx, ws, params):
        await ws.send_str(json.dumps({"t": "state", **params}))

    async def caps(ctx):
        return {"talk": True}

    async def go():
        async with World(areas={"x": {"HANDLERS": {"talk.open": open_}, "SOCKETS": {"talk": serve},
                                      "caps": caps}}) as w:
            phone = await w.browser(unlocked=True)
            ticket = (await phone.req("talk.open", rtc=True))["data"]["ticket"]
            ws = await w.socket("/ws/talk")
            await ws.send_str(json.dumps({"ticket": ticket}))
            assert json.loads((await ws.receive(timeout=5)).data) == {"t": "state", "phase": "ringing"}
    asyncio.run(go())


@pytest.mark.skipif(not INSTALL.exists(), reason=f"no specification on this PC: {INSTALL}")
def test_the_setup_brings_the_folder_and_the_library():
    rows = INSTALL.read_text().splitlines()
    assert any(row.lstrip().startswith("| the package `vpc/`") and "`talk/**`" in row for row in rows)
    assert any(row.lstrip().startswith("| app, with a desktop (GNOME") and "libspeexdsp1" in row for row in rows)
