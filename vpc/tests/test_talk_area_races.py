"""What happens while a line of the talk is being ended: a button of the notice at that moment, a newer line that
waits, and an unlock that ends on top of it."""
import asyncio

from test_agent_core_world import eventually
from test_talk_area_ends import mutes
from test_talk_area_world import ends, on_pc, to

from vpc.agent.areas import talk
from vpc.agent.devices import talk as devices

PRESSED = [3, {"t": "muted", "on": True}]
CLOSED_AT_THE_PC = [0, {"t": "closed", "reason": "ended_here"}]


async def told(pc, ws, **message):
    """A wish of the test that the program has taken before anything else happens."""
    await to(ws, **message)
    await eventually(lambda: [one for one in pc.heard(0) if one["t"] == message["t"]])


@on_pc()
async def test_buttons_pressed_while_the_speaker_is_slow_to_get_ready_still_count(pc):
    ws = await pc.line()
    await told(pc, ws, t="at_end", says=[PRESSED, CLOSED_AT_THE_PC])
    change, busy = devices._change, asyncio.Event()

    async def slow(*args):
        busy.set()
        await asyncio.sleep(talk.LAST_WORDS + 1)    # longer than the end of a line waits for the program's last words
        await change(*args)
    devices._change = slow
    try:
        await to(ws, t="say", kind=3, message={"t": "tone"})
        await asyncio.wait_for(busy.wait(), 5)
        await ws.close()
        closed, = await pc.over(1)
    finally:
        devices._change = change
    assert closed["why"] == "ended_here"
    await (await pc.line()).close()
    assert mutes(pc) == [False, True]


@on_pc()
async def test_a_tone_into_a_muted_or_quiet_speaker_does_not_count(pc):
    louder = devices.louder
    spoils = (lambda: setattr(pc.room.speaker(), "mute", 1), lambda: pc.room.turn(0.2, 0.2))
    for count, spoil in enumerate(spoils, 1):
        async def spoiled(app, speaker, spoil=spoil):
            await louder(app, speaker)
            spoil()                                 # somebody else, while the tone rings
        devices.louder = spoiled
        try:
            assert await ends(await pc.open()) == "no_tone"
        finally:
            devices.louder = louder
        assert (await pc.over(count))[-1]["why"] == "no_tone"


@on_pc()
async def test_a_waiting_line_that_goes_away_keeps_the_place_until_the_first_has_ended(pc):
    pc.room.turn(0.1, 0.1)
    first = await pc.line()
    await told(pc, first, t="deaf")                 # ending it takes 2 s
    waiting = await pc.open()
    await asyncio.sleep(0.3)
    waiting._writer.transport.abort()               # its browser drops while it waits for the first
    await pc.line()
    await eventually(lambda: len(pc.events("talk_open")) == 2)
    said = [line["ev"] for line in pc.w.root.lines() if line["ev"].startswith("talk_")]
    assert said == ["talk_open", "talk_close", "talk_open"]     # never two conversations at once
    assert pc.room.loud() == ([0.4, 0.4], False)    # and the first did not put the volume back under the third


@on_pc()
async def test_end_at_the_pc_just_as_a_newer_line_takes_over(pc):
    """The app's line was cut and it asks by itself; the room ends the old one at that moment."""
    old = await pc.line()
    await told(pc, old, t="at_end", says=[PRESSED, CLOSED_AT_THE_PC])
    new = await pc.open(again=True)
    assert await ends(new) == "ended_here"
    assert [one["why"] for one in await pc.over(1)] == ["ended_here"] and len(pc.configs()) == 1


@on_pc()
async def test_an_unlock_that_ends_while_a_line_closes_leaves_nothing_undone(pc):
    pc.room.turn(0.1, 0.1)
    ws = await pc.line()
    await told(pc, ws, t="deaf")                    # ending it takes 2 s
    pc.w.later(901)
    assert await ends_soon(ws) == "quiet"
    pc.w.root.unlocked.clear()
    pc.w.root.event("lock_all")
    closed, = await pc.over(1)
    assert closed["why"] == "quiet" and pc.room.loud() == ([0.1, 0.1], False)


async def ends_soon(ws) -> str:
    """The reason of `closed`, read while the line is still closing."""
    while (said := await ws.receive_json(timeout=5))["t"] != "closed":
        pass
    return said["reason"]
