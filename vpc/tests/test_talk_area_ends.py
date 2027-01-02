"""The ends of a talk (contracts 14.6): what outlives a line, the 15 minutes, the unlock, a lost connection and a
killed agent."""
import asyncio
import json
from unittest import TestCase

import pytest
from test_agent_core_world import eventually
from test_talk_area_world import ends, named, on_pc, rest, to

from vpc.agent.areas import talk


def mutes(pc) -> list[bool]:
    return [config["muted"] for config in pc.configs()]


async def press(ws, on: bool):
    """A button of the notice at the PC."""
    await to(ws, t="say", kind=3, message={"t": "muted", "on": on})
    await to(ws, t="say", kind=0, message={"t": "pressed"})
    await named(ws, "pressed")                          # the agent has had both


async def room_ends(pc):
    ws = await pc.line()
    await to(ws, t="room_end")
    assert await ends(ws) == "ended_here"
    return await pc.over(1)


@on_pc()
async def test_a_mute_of_the_room_outlives_its_line_by_2_minutes(pc):
    ws = await pc.line()
    await press(ws, True)
    assert pc.w.app.state["talk_muted"] == 0
    await ws.close()
    await pc.over(1)
    pc.w.later(100)
    ws = await pc.line(await pc.w.browser("laptop", unlocked=True))     # every device
    await ws.close()
    await pc.over(2)
    pc.w.later(121)
    await (await pc.line()).close()
    assert mutes(pc) == [False, True, False]


@on_pc()
async def test_a_line_that_starts_muted_stays_counted_as_muted(pc):
    ws = await pc.line()
    await press(ws, True)
    await ws.close()
    await pc.over(1)
    ws = await pc.line()
    pc.w.later(300)                                     # longer than the 2 minutes, then the line is cut
    await ws.close()
    await pc.over(2)
    await (await pc.line()).close()
    assert mutes(pc) == [False, True, True]


@on_pc()
async def test_only_switching_it_on_at_the_pc_ends_that_earlier(pc):
    ws = await pc.line()
    await press(ws, True)
    await ws.close()
    await pc.over(1)
    ws = await pc.line()
    await press(ws, False)
    await ws.close()
    await pc.over(2)
    await (await pc.line()).close()
    assert mutes(pc) == [False, True, False]


@on_pc()
async def test_after_end_at_the_pc_the_line_does_not_come_back_by_itself(pc):
    closed, = await room_ends(pc)
    assert closed["why"] == "ended_here"
    ws = await pc.open(again=True)
    assert await rest(ws) == [{"t": "closed", "reason": "ended_here"}]
    assert len(pc.configs()) == 1 and len(pc.events("talk_open")) == 1
    await (await pc.line()).close()                     # his tap on "Talk again"
    await pc.over(2)
    await (await pc.line(again=True)).close()           # that one comes back as any other
    assert mutes(pc) == [False, True, True]


@on_pc()
async def test_after_2_minutes_it_may_come_back(pc):
    await room_ends(pc)
    pc.w.later(121)
    await (await pc.line(again=True)).close()
    assert mutes(pc) == [False, False]


@on_pc()
async def test_the_line_that_was_cut_learns_of_an_end_at_the_pc_on_the_next_one(pc):
    cut = await pc.line()
    await to(cut, t="room_end")                         # the app never reads the `closed` of this one
    ws = await pc.open(again=True)
    assert await ends(ws) == "ended_here" and len(pc.configs()) == 1


@on_pc()
async def test_15_minutes_without_a_touch_end_it_whatever_is_heard(pc):
    ws = await pc.line()
    pc.w.later(600)
    ws = await pc.line(again=True)                      # a new line does not lengthen them
    for _ in range(3):
        await ws.send_bytes(b"\x04\x01\x00\x00voice")
        await to(ws, t="heard", seq=1, lost=0, via="relay")
    pc.w.later(301)
    assert await ends(ws) == "quiet"
    assert [one["why"] for one in await pc.over(2)] == ["moved", "quiet"]


@on_pc()
async def test_a_touch_lengthens_them_and_counts_as_use_and_nothing_else_does(pc):
    ws = await pc.line()
    pc.w.later(600)
    used = len(pc.w.root.of("active"))
    await ws.send_bytes(b"\x04\x01\x00\x00voice")
    await to(ws, t="heard", seq=1, lost=0, via="relay")
    await to(ws, t="volume", value=0.8)
    await eventually(lambda: [one for one in pc.heard(0) if one["t"] == "heard"])
    assert len(pc.w.root.of("active")) == used
    await to(ws, t="here")
    await eventually(lambda: len(pc.w.root.of("active")) == used + 1)
    pc.w.later(600)
    await asyncio.sleep(1.2)
    assert not pc.events("talk_close")
    pc.w.later(301)
    assert await ends(ws) == "quiet"


@on_pc()
async def test_the_end_of_the_unlock_ends_the_program_within_2_seconds(pc):
    ws = await pc.line()
    pc.w.root.unlocked.clear()
    pc.w.root.event("lock_all")
    await eventually(lambda: pc.heard("SIGTERM") and pc.events("talk_close"), 2)
    assert pc.events("talk_close")[0]["why"] == "ended"
    await rest(ws)
    assert ws.close_code == 4001


@on_pc()
async def test_a_lost_connection_ends_the_program_and_puts_the_volume_back(pc):
    pc.room.turn(0.1, 0.1)
    ws = await pc.line()
    ws._writer.transport.abort()
    closed, = await pc.over(1)
    assert closed["why"] == "ended" and pc.room.loud() == ([0.1, 0.1], False)
    assert (await pc.b.req("talk.open", rtc=False))["ok"]


@on_pc()
async def test_the_reason_of_the_program_is_what_the_log_says(pc):
    ws = await pc.line()
    await to(ws, t="say", kind=0, message={"t": "closed", "reason": "device"})
    await to(ws, t="die")
    assert [one["t"] for one in await rest(ws) if one["t"] != "volume"] == ["closed"]     # it has said why already
    assert (await pc.over(1))[0]["why"] == "device"


@on_pc()
async def test_a_program_that_dies(pc):
    with TestCase().assertLogs("vpc.agent", "WARNING") as said:
        ws = await pc.line()
        await to(ws, t="die")
        assert await ends(ws) == "failed"
        assert (await pc.over(1))[0]["why"] == "failed"
    assert any("the sound program stopped by itself (exit 3)" in line for line in said.output), said.output


@on_pc()
async def test_end_of_his(pc):
    ws = await pc.line()
    await to(ws, t="end")
    assert [(one["t"], one["reason"]) for one in await rest(ws) if one["t"] == "closed"] == [("closed", "ended")]
    assert (await pc.over(1))[0]["why"] == "ended"


@on_pc()
async def test_an_agent_that_ends_puts_the_volume_back_first(pc):
    pc.room.turn(0.1, 0.1)
    await pc.line()
    await pc.w.app.stop()
    assert pc.room.loud() == ([0.1, 0.1], False) and pc.heard("SIGTERM")
    pc.w.app = pc.w._app()                              # for the end of the world, which stops it once more
    await pc.w.app.start()


async def killed(pc, monkeypatch):
    """The agent dies while a line runs, and a new one starts."""
    async def dies(ctx, line, child, listening):
        if child:
            child.proc.kill()
            await child.proc.wait()

    with monkeypatch.context() as now:
        now.setattr(talk, "_close", dies)
        await pc.w.restart()


def test_after_a_killed_agent(tmp_path, monkeypatch):
    """Nothing of the old one runs any more: the volume and the mute of the room are what its files say."""
    @on_pc()
    async def run(pc):
        pc.room.turn(0.1, 0.1)
        ws = await pc.line()
        await press(ws, True)
        await killed(pc, monkeypatch)
        await eventually(lambda: pc.room.loud() == ([0.1, 0.1], False))
        assert "talk_before" not in pc.w.app.state
        assert abs(pc.w.app.state["talk_muted"] - pc.w.app.clock.now() - 120) < 5
        pc.b = await pc.w.browser(unlocked=True)
        await (await pc.line()).close()
        assert json.loads(open(pc.w.app.state.path).read())["talk_muted"] == 0
        assert mutes(pc) == [False, True]
    run(tmp_path, monkeypatch)


@pytest.mark.parametrize("line", [False, True], ids=["nobody talks", "a line runs by then"])
def test_a_volume_that_the_start_after_a_crash_could_not_put_back(tmp_path, monkeypatch, line):
    """After a power cut the agent runs before the sound server knows the speaker."""
    @on_pc()
    async def run(pc):
        pc.room.turn(0.1, 0.1)
        await pc.line()
        speaker = pc.room.sinks.pop(1)
        await killed(pc, monkeypatch)
        await asyncio.sleep(0.3)
        assert "talk_before" in pc.w.app.state          # the first try was in vain
        pc.room.sinks.append(speaker)
        if line:
            ws = await pc.line(await pc.w.browser(unlocked=True))
            pc.w.later(2 * talk.AGAIN)
            await asyncio.sleep(0.3)
            assert pc.room.loud() == ([0.4, 0.4], False)        # not under a conversation
            await ws.close()
        pc.w.later(talk.AGAIN)
        await eventually(lambda: pc.room.loud() == ([0.1, 0.1], False))
        assert "talk_before" not in pc.w.app.state
    run(tmp_path, monkeypatch)
