"""Every way in which a conversation ends or breaks (SPEC talk, slice 7, tests 4 to 6). After each fault the microphone
of the PC is closed within 4 s, read from the private sound server and never from the child."""
import asyncio
import shutil
import time
from pathlib import Path

import pytest
from talk_faults import (CUT, ENDED_HERE, GONE, HIDDEN, MUTED, SHOWN, VOLUME, as_before, by_hand, check_files,
                         check_log, notices_hidden_when_locked, open_again, rang)
from talk_sound import Tap
from talk_world import Talkers, World
from test_screen_world import XVFB, needs, until

pytestmark = [needs(XVFB, "go", "node", "dbus-daemon", "pulseaudio", "pactl", "parec"),
              pytest.mark.skipif(not shutil.which("/usr/bin/python3"), reason="no system Python")]


@pytest.fixture(scope="module")
def world():
    running = World()
    as_before(running)
    yield running
    running.stop()


@pytest.fixture(scope="module")
def person(world):
    """The browser that he has in his hand; another one after the first was killed."""
    return {"browser": world.enter(world.browser())}


@pytest.fixture
def browser(world, person):
    yield person["browser"]
    # Whatever a fault has left behind: the next one begins on a fresh page, two minutes later. The clock goes on only
    # when the agent is done with the line, which it is when the volume is back: else the 2 minutes for which a line
    # stays muted would be counted from the later time.
    world.overview(person["browser"])
    until(lambda: not world.recordings.now() and world.sound.speaker() == VOLUME, 8, "the end of the line")
    world.stack.later(125)


@pytest.fixture
def tap(world):
    """What the loudspeaker of the PC plays."""
    found = Tap(world.sound.env, "speaker")
    time.sleep(0.3)
    yield found
    found.end()


# ---- 4: every fault

@pytest.mark.parametrize("device", ["speaker", "mic"])
def test_a_device_of_the_pc_is_taken_away(world, browser, device):
    world.talk(browser)
    since = world.sound.unplug(device)
    try:
        world.closed(f"the {device} was removed", since)
        browser.wait(GONE.format(pc=world.pc.name))
    finally:
        world.sound.plug(device)
        as_before(world)


def test_the_line_is_cut_and_comes_back(world, browser, tap):
    world.talk(browser)
    since = time.monotonic()
    world.stack.end("front")
    try:
        world.closed("the line was cut (the front stopped)", since)
        browser.wait(CUT.format(pc=world.pc.name))
    finally:
        back = time.monotonic()
        world.stack.start_front()
    open_again(world, browser, tap, back)
    talkers = Talkers(world.sound)
    try:
        time.sleep(14)
        talkers.both_hear("after the cut")
    finally:
        talkers.end()
    world.hang_up(browser)


def test_a_muted_line_that_is_cut_rings_and_records_nothing(world, browser, tap):
    world.talk(browser)
    world.closed("Mute the microphone at the PC, before the cut", world.services.press("mute"))
    browser.wait(MUTED)
    world.stack.end("front")
    try:
        browser.wait(CUT.format(pc=world.pc.name))
    finally:
        back = time.monotonic()
        world.stack.start_front()
    browser.wait(MUTED, 30)
    until(lambda: rang(tap, back), 8, "the tone of the new line")
    time.sleep(3)
    assert not world.recordings.seen(back), "a line that was switched off at the PC has recorded"
    world.services.press("unmute")                  # "Switch the microphone on", at the PC
    until(lambda: world.recordings.now() == 1, 3, "the recording")
    world.hang_up(browser)


def test_end_at_the_pc_while_the_app_hears_nothing(world, browser, tap):
    world.talk(browser)
    browser.do("line", hold=True)
    since = world.services.press("end")
    world.closed("End at the PC, unheard by the app", since)
    browser.wait(ENDED_HERE.format(pc=world.pc.name), 25)
    assert not rang(tap, since + 0.2), "a second tone rang after End at the PC"
    assert not world.recordings.seen(since + 4)


def test_mute_and_end_at_the_pc(world, browser):
    world.talk(browser)
    world.closed("Mute the microphone at the PC", world.services.press("mute"))
    browser.wait(MUTED)
    world.services.press("unmute")
    until(lambda: world.recordings.now() == 1, 3, "the recording")
    world.closed("End at the PC", world.services.press("end"))
    browser.wait(ENDED_HERE.format(pc=world.pc.name))


def test_the_page_is_hidden(world, browser, tap):
    world.talk(browser)
    since = time.monotonic()
    browser.do("eval", js=HIDDEN)
    world.closed("the page was hidden", since)
    back = time.monotonic()
    browser.do("eval", js=SHOWN)
    open_again(world, browser, tap, back)
    world.hang_up(browser)


def test_the_pc_is_locked_and_shows_no_notices_there(world, browser, tap):
    with notices_hidden_when_locked(world) as lock:
        world.talk(browser)
        since = time.monotonic()
        lock(True)
        world.closed("the PC was locked and shows no notices there", since)
        browser.wait(f"{world.pc.name} is locked and cannot show the notice, so its microphone is off.")
        back = time.monotonic()
        lock(False)
        open_again(world, browser, tap, back)
        world.hang_up(browser)


def test_lock_everything(world, browser):
    world.talk(browser)
    browser.click("Settings")                                       # on a phone, while he talks
    browser.click("This app", begins=True)
    browser.click("Lock everything", begins=True)
    assert world.recordings.now() == 1, "the conversation did not go on over the other pages"
    since = time.monotonic()
    browser.click("Lock everything", last=True)                     # the answer to the question
    world.closed("\"Lock everything\"", since)
    world.type_pin(browser)                                         # the app shows the lock by itself


def test_the_agent_is_killed_and_started_again(world, browser, tap):
    world.talk(browser)
    agent = world.stack.programs.pop(f"{world.pc.name}-agent")
    since = time.monotonic()
    agent.kill()
    try:
        agent.wait(10)
        world.closed("the agent was killed with SIGKILL", since)
        browser.wait(CUT.format(pc=world.pc.name), 15)
    finally:
        back = time.monotonic()
        world.pc.start_agent()
    open_again(world, browser, tap, back)
    world.hang_up(browser)


def test_the_browser_is_killed(world, person):
    browser = person["browser"]
    world.talk(browser)
    since = time.monotonic()
    browser.do("kill")
    world.closed("the browser was killed", since)
    browser.end()
    until(lambda: world.sound.speaker() == VOLUME, 8, "the end of the line")
    world.stack.later(125)
    person["browser"] = world.enter(world.browser())


# ---- 5: who may not

def test_a_second_browser_reads_that_the_line_is_in_use(world, browser):
    world.talk(browser)
    second = world.enter(world.browser())
    try:
        second.wait("In use since")
        assert second.do("disabled", name="Talk")
    finally:
        second.end()
    world.hang_up(browser)


def test_without_devices_the_button_is_grey_and_the_pc_refuses(world, browser):
    try:
        world.sound.unplug("speaker")
        world.sound.unplug("mic")
        browser.wait("This PC has no microphone and speaker.", 10)
        assert browser.do("disabled", name="Talk")
        answer = asyncio.run(by_hand(world, lambda phone: phone.ask("req", act="talk.open", args={"rtc": False})))
        assert answer["ok"] is False and answer["code"] == "not_supported", answer
    finally:
        world.sound.plug("speaker")
        world.sound.plug("mic")
        as_before(world)


def test_with_the_microphone_refused_no_tone_sounds_at_the_pc(world, tap):
    refused = world.enter(world.browser(mic=False))
    try:
        since = time.monotonic()
        refused.click("Talk")
        refused.wait("The microphone is blocked for this page.", 10)
        time.sleep(3)
        assert not rang(tap, since) and not world.recordings.seen(since)
    finally:
        refused.end()


# ---- 6: afterwards

def test_afterwards_all_is_as_before(world, person):
    browser = person["browser"]
    world.stack.later(125)
    world.overview(browser)
    world.talk(browser)
    assert world.sound.speaker() != VOLUME
    time.sleep(2)
    world.hang_up(browser)
    until(lambda: world.sound.speaker() == VOLUME, 4, "the volume and the mute as before")
    assert world.sound.defaults() == ("ear", "app_mic")
    time.sleep(1)                                   # a line of the log is written behind the end of a line
    check_log(asyncio.run(by_hand(world, lambda phone: phone.signed("vpc.audit", {"limit": 200}))))
    folders = [world.stack.dir, world.built, Path(world.sound.folder)]
    check_files(folders)
    assert world.running(), "the way that looks for processes finds none although the world runs"
    world.stop()
    assert world.running() == []
    assert not [folder for folder in folders if folder.exists()]
