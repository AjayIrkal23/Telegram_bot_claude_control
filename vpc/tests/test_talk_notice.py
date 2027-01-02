"""The notice at the PC (SPEC talk 4.3, 5.6): what it says, that it stays, and that the microphone is closed while the
desktop cannot show it."""
# ruff: noqa: F811  (the world's fixtures, imported and then asked for by name)
import time

import pytest
from test_screen_world import until
from test_talk_world import NEEDS, child, opened, room, services  # noqa: F401

pytestmark = NEEDS
ON = "Ajay can hear this room. The microphone is on."


def title(services) -> str:
    return services.notices()[-1]["args"][3]


def test_it_says_who_hears_the_room_and_has_two_buttons(room, services, child):
    services.order("hold", on=True)
    one = child()
    first = until(services.notices)[0]
    app, replaces, _, title, body, actions, hints, timeout = first["args"]
    assert (app, replaces, title, timeout) == ("Docketrun Assist", 0, "Microphone off: Ajay is talking here", 0)
    assert body == "The microphone opens after the tone."
    assert actions == ["default", "", "mute", "Mute the microphone", "end", "End"]      # `default` draws no button
    assert hints == {"urgency": 2, "resident": True, "transient": True, "x-gnome-privacy-scope": "system"}
    services.order("hold", on=False)
    opened(one, room)
    until(lambda: services.body() == ON)
    # GNOME 42 drops the buttons of a notice whose words change in place, and shows a queued one only when a notice
    # comes: so each change closes the old one and then sends a new one
    sent = services.notices()
    calls = [line for line in services.log.lines() if line.get("call") in ("Notify", "CloseNotification")]
    assert [line["call"] for line in calls] == ["Notify"] + ["CloseNotification", "Notify"] * (len(sent) - 1)
    assert [notice["args"][1] for notice in sent] == [0] * len(sent)
    assert [call["args"][0] for call in services.calls("CloseNotification")] == [notice["id"] for notice in sent[:-1]]


def test_a_button_of_the_notice_that_is_just_going_still_counts(room, services, child):
    one = child()
    opened(one, room)
    until(lambda: services.body() == ON)
    services.order("press", id=services.notices()[-2]["id"], action="mute")
    one.until_state(3, room="muted")
    assert one.muted() == [True]


def test_a_closed_or_clicked_notice_comes_back_at_most_once_a_second(room, services, child):
    one = child()
    opened(one, room)
    until(lambda: services.body() == ON)
    count, at = len(services.notices()), time.monotonic()
    services.order("shut", id=services.notices()[-1]["id"])
    until(lambda: len(services.notices()) > count, 1, "the notice again")
    first = time.monotonic()
    assert services.body() == ON
    services.order("shut", id=services.notices()[-1]["id"])
    until(lambda: len(services.notices()) > count + 1, 3, "the notice a third time")
    assert time.monotonic() - first >= 0.8
    services.press("default")                                       # a click takes the banner away
    until(lambda: len(services.notices()) > count + 2, 3, "the notice after a click")
    assert room.recordings.now() == 1 and room.recordings.changes[-1][0] < at and one.state()["room"] == "on"


def test_the_title_begins_with_the_microphone(room, services, child):
    """The locked screen of GNOME shows one cut line: the title has to say it alone."""
    one = child()
    opened(one, room)
    until(lambda: title(services) == "Microphone on: Ajay hears this room")
    services.press("mute")
    one.until_state(3, room="muted")
    until(lambda: title(services) == "Microphone off: Ajay is talking here")
    services.press("unmute")
    opened(one, room)
    until(lambda: title(services) == "Microphone on: Ajay hears this room")
    one.agent("mic", muted=True)
    until(lambda: title(services) == "Microphone off: Ajay is talking here")
    one.agent("mic", muted=False)
    opened(one, room)
    one.app("pause")
    until(lambda: services.body() == "The line is interrupted. The microphone is off.")
    assert title(services) == "Microphone off: Ajay is talking here"


@pytest.mark.parametrize("name,plain,escaped", [
    ("<b>&", "b+", "&lt;b&gt;&amp;"), ("R&D", "R+D", "R&amp;D"), ("Ajay <home>", "Ajay home", "Ajay &lt;home&gt;"),
    ("A\u202ejay\u2066\n", "Ajay", "Ajay"),                 # what turns the direction, and a control character
    ("\u0cb0\u200d\u0ccd\u0caf", "\u0cb0\u200d\u0ccd\u0caf", "\u0cb0\u200d\u0ccd\u0caf"),    # a joiner belongs to it
    ("<\u202e>", "Somebody", "&lt;&gt;")])
def test_a_name_that_is_no_plain_text(room, services, child, name, plain, escaped):
    """The locked screen of GNOME 42 reads the title as markup and stays empty when it is none, but the banner shows an
    escaped one as it stands: so no such character may be in it. The second line is markup in both."""
    one = child(name=name)
    opened(one, room)
    until(lambda: "can hear" in services.body())
    assert title(services) == f"Microphone on: {plain} hears this room"
    assert services.body() == f"{escaped} can hear this room. The microphone is on."


@pytest.mark.parametrize("name", ["shell", "notes"])
def test_a_desktop_that_starts_anew_closes_the_microphone_until_the_notice_is_back(room, services, child, name):
    one = child()
    opened(one, room)
    tones = len(one.tones())
    at = services.order("drop", name=name)
    room.recordings.ended(at)
    one.until_state(3, phase="ringing")
    count = len(services.notices())
    time.sleep(1.5)
    assert len(one.tones()) == tones and not room.recordings.now()
    assert len(services.notices()) == count                         # nothing is sent into a shell that is gone
    since = services.order("take", name=name)
    opened(one, room)
    assert services.notices()[count]["args"][1] == 0                # a new notice: the old one is lost
    assert len(one.tones()) == tones + 1
    assert room.recordings.first(since) >= room.ear.since(since)[-1] - 0.05


def test_a_notice_that_does_not_come_back_ends_the_line(room, services, child):
    one = child()
    opened(one, room)
    at = services.order("drop", name="shell")
    room.recordings.ended(at)
    assert one.closed(14) == "no_notice" and 9.5 <= time.monotonic() - at <= 12


def test_a_paused_line_stays_paused_when_the_desktop_starts_anew(room, services, child):
    one = child()
    opened(one, room)
    room.recordings.ended(one.app("pause"))
    one.until_state(3, phase="paused")
    tones, count, since = len(one.tones()), len(services.notices()), time.monotonic()
    services.order("drop", name="shell")
    time.sleep(0.5)
    services.order("take", name="shell")
    until(lambda: len(services.notices()) > count, 3, "the notice again")
    time.sleep(1.5)
    assert one.state()["phase"] == "paused" and len(one.tones()) == tones and not room.recordings.seen(since)


def test_a_refusal_in_the_middle_closes_the_microphone_until_it_is_taken(room, services, child):
    one = child()
    opened(one, room)
    until(lambda: services.body() == ON)
    services.order("refuse", on=True)
    at = services.order("shut", id=services.notices()[-1]["id"])
    room.recordings.ended(at, 1.5)
    time.sleep(1.5)
    assert not room.recordings.now() and not one.of("closed")
    services.order("refuse", on=False)
    opened(one, room)


def standing(services) -> set:
    """The ids of the notices that are on the screen."""
    gone = [call["args"][0] for call in services.calls("CloseNotification")]
    gone += [line["order"]["id"] for line in services.log.lines() if line.get("order", {}).get("do") == "shut"]
    return {notice["id"] for notice in services.notices()} - set(gone)


def hidden(services):
    """Super+N and then Escape, as a real GNOME Shell 42.9 does it: the banner goes without a word. Only a notice that
    is marked as passing is taken away then, and the desktop says that it is closed."""
    notice = services.notices()[-1]
    if notice["args"][6].get("transient"):
        services.order("shut", id=notice["id"])


def test_a_hidden_notice_comes_back_and_nothing_else_happens(room, services, child):
    one = child()
    opened(one, room)
    until(lambda: services.body() == ON)
    tones, count, at = len(one.tones()), len(services.notices()), time.monotonic()
    hidden(services)
    until(lambda: len(services.notices()) > count, 2, "the notice again")
    time.sleep(1.5)
    assert len(services.notices()) == count + 1 and standing(services) == {services.notices()[-1]["id"]}
    assert len(one.tones()) == tones and room.recordings.now() == 1 and room.recordings.changes[-1][0] < at


def test_the_agent_learns_the_number_of_each_notice(room, services, child):
    """It takes the last one away when the program cannot do that itself."""
    one = child()
    opened(one, room)
    until(lambda: services.body() == ON)
    services.press("mute")
    one.until_state(3, room="muted")
    sent = [notice["id"] for notice in services.notices()]
    until(lambda: [report["id"] for report in one.reports if report["t"] == "notice"] == sent, 3, "every number")


def test_a_notice_that_the_desktop_draws_too_late_is_taken_away_again(room, services, child):
    """`Notify` that takes longer than the child waits: nobody would know the buttons of that notice, and it would say
    after the end that somebody talks with the room."""
    one = child()
    opened(one, room)
    until(lambda: services.body() == ON)
    count = len(services.notices())
    services.order("hold", on=True)
    services.order("shut", id=services.notices()[-1]["id"])
    until(lambda: not room.recordings.now(), 6, "the closed microphone")
    time.sleep(1.5)
    assert len(services.notices()) == count + 1                     # not one more each second into a desktop that hangs
    services.order("hold", on=False)
    opened(one, room)
    until(lambda: standing(services) == {services.notices()[-1]["id"]}, 3, "one notice and no other")
    one.app("end")
    assert one.closed() == "ended"
    assert not standing(services)


def test_a_notice_that_comes_when_the_line_was_given_up_is_taken_away(room, services, child):
    services.order("hold", on=True)
    one = child()
    until(lambda: one.of("closed"), 8, "closed")
    services.order("hold", on=False)
    assert one.closed() == "no_notice"
    assert services.notices() and not standing(services)
