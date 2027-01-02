"""The whole way of a conversation (SPEC talk, slice 7, tests 1 to 3): a real browser, the front, the door, the agent
and the child on a private desktop. What each side says is read from the private sound server at the other side."""
import shutil
import time

import pytest
from talk_measure import loudest
from talk_sound import Tone, Voice
from talk_world import Talkers, World
from test_screen_world import XVFB, needs

from vpc.tests.data.talk.room_speech import HIS, db, rms, speech

pytestmark = [needs(XVFB, "go", "node", "dbus-daemon", "pulseaudio", "pactl", "parec"),
              pytest.mark.skipif(not shutil.which("/usr/bin/python3"), reason="no system Python")]


@pytest.fixture(scope="module")
def world():
    running = World()
    yield running
    running.stop()


@pytest.fixture(scope="module")
def both(world):
    """A browser as it is: it offers the direct line beside the socket."""
    return world.enter(world.browser())


@pytest.fixture(scope="module")
def relay(world):
    """A browser whose page has no direct line."""
    return world.enter(world.browser(direct=False))


@pytest.mark.parametrize("line", ["the direct line alone", "the server alone"])
def test_both_hear_each_other(world, both, relay, line):
    direct = line.startswith("the direct")
    browser = both if direct else relay
    if direct:
        browser.do("line", binary=False)        # no voice gets through the socket: what is heard came directly
    try:
        took = world.talk(browser)
        print(f"MEASURED {line}: {took:.2f} s from the tap to the open line")
        assert took <= 5
        talkers = Talkers(world.sound)
        try:
            time.sleep(14)
            talkers.both_hear(line)
        finally:
            talkers.end()
        world.hang_up(browser)
    finally:
        browser.do("line", binary=True)


def echo_of_his_voice(world, browser) -> float:
    """By how many dB his voice comes back lower in one conversation: in seconds 4 to 10 or 10 to 13, whichever is
    worse. His voice, because the canceller learns no room from a pure tone."""
    # `adjust_time=0`: the module would go on changing its sample rate to hold its delay, which no loudspeaker and
    # microphone of one room do, and no canceller can follow (measured: 0 to 28 dB then, 28 to 56 dB without).
    loop = world.sound.pactl("load-module", "module-loopback", "source=speaker.monitor", "sink=room",
                             "latency_msec=40", "adjust_time=0").strip()
    said = []
    try:
        world.talk(browser)
        talkers, began = Talkers(world.sound, []), time.monotonic()
        try:
            said.append(Voice(world.sound.env, "voice", speech(HIS, 3000)))
            time.sleep(14)
            heard = {(name, start): talkers.taps[name].heard(began + start, began + end)
                     for start, end in ((4, 10), (10, 13)) for name in ("speaker", "room", "ear")}
            said.append(Tone(world.sound.env, "room", 1320))        # and he goes on speaking
            time.sleep(3.5)
            now = time.monotonic()
            amplitude, above = loudest(talkers.taps["ear"].heard(now - 3, now - 0.2), 1320)
        finally:
            for one in said:
                one.stop()
            talkers.end()
        world.hang_up(browser)
    finally:
        world.sound.pactl("unload-module", loop)
    back, later = (-db(heard["ear", start], heard["speaker", start]) for start in (4, 10))
    print(f"MEASURED echo of his voice: {back:.1f} dB lower in seconds 4 to 10, {later:.1f} dB in seconds 10 to 13; "
          f"the room meanwhile {amplitude:.0f} loud at his ear, {above:.0f} dB above its neighbours")
    assert min(rms(heard["speaker", start]) for start in (4, 10)) > 500, "the loudspeaker says nothing"
    assert abs(db(heard["room", 4], heard["speaker", 4])) < 6, "the loudspeaker does not reach the room"
    assert amplitude > 100 and above >= 20, "the room is not heard while he speaks, so silence proves nothing"
    return min(back, later)


def test_his_echo_comes_back_25_db_lower(world, both):
    """A PC that stands still for longer than 40 ms loses sound of the microphone. Then the echo has moved, and for a
    second or two it is only held back, by about 20 dB (SPEC talk 8). So a conversation that misses the limit is no
    proof yet, and two more have to hold it."""
    if echo_of_his_voice(world, both) < 25:
        assert min(echo_of_his_voice(world, both) for _ in range(2)) >= 25


def test_a_weak_line_is_told_and_never_later_and_later(world, relay):
    world.talk(relay)
    talkers = Talkers(world.sound)
    try:
        time.sleep(2)
        relay.do("counts")
        began = time.monotonic()
        time.sleep(9)
        counted, lasted = relay.do("counts"), time.monotonic() - began
        rate = {way: 0.8 * count / lasted for way, count in counted.items()}
        print(f"MEASURED before: {', '.join(f'{way} {count / lasted:.0f} B/s' for way, count in counted.items())}")
        relay.do("line", rate=rate)
        slow = time.monotonic()
        relay.wait("The line is weak. Words may get lost.", 15)
        print(f"MEASURED \"The line is weak\" after {time.monotonic() - slow:.1f} s")
        for after in (30, 75):
            time.sleep(max(0.0, slow + after - time.monotonic()))
            # A weak line loses and shifts words, as the notice says. Over 20 s a wrong lag reaches 0.59 at most.
            talkers.both_hear(f"weak line after {after} s", limit=3.0, seconds=20, most=6.0, sure=0.65)
    finally:
        relay.do("line", rate=None)
        talkers.end()
    world.hang_up(relay)
