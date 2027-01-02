"""The rows of the topic `monitors` (contracts 10.4), and who has the mouse and keyboard: what the agent reads out of
Mutter's and xrandr's words."""
from dbus_fast import Message, MessageType
from test_screen_agent_world import GIRNI, MERCY

from vpc.screen.capture import NAME, Capture
from vpc.screen.monitors import from_mutter, from_xrandr, refresh


def test_rows_of_mercy():
    rows = from_mutter(MERCY["data"])
    assert rows == [{"id": "HDMI-3", "name": "TCL", "x": 0, "y": 0, "w": 1920, "h": 1080, "primary": False},
                    {"id": "DP-4", "name": "Samsung", "x": 1920, "y": 0, "w": 1920, "h": 1080, "primary": True},
                    {"id": "HDMI-2", "name": "LG", "x": 3840, "y": 0, "w": 1920, "h": 1080, "primary": False}]


def test_how_often_a_monitor_changes():
    """`31/1` on a monitor with 30 pictures a second, as 4K over an old cable, would give no picture at all."""
    assert refresh(MERCY["data"], "DP-4") == 60 and refresh(MERCY["data"], "DP-9") == 30
    slow = (1, [(("X", "", "", ""), [("m", 3840, 2160, 29.97, 1.0, [], {"is-current": True})], {})], [], {})
    assert refresh(slow, "X") == 29


def test_rows_of_girni_without_the_outputs_of_its_board():
    assert from_xrandr(GIRNI) == [{"id": "DP-3", "name": "DP-3", "x": 0, "y": 0, "w": 1920, "h": 1080, "primary": True}]
    assert from_xrandr("Monitors: 0\n") == []
    # a monitor that somebody set up by hand has no `+`, and the child lists it too
    by_hand = "Monitors: 2\n 0: *left 400/100x720/190+0+0  DP-3\n 1: right 880/200x720/190+400+0\n"
    assert [(row["id"], row["x"], row["primary"]) for row in from_xrandr(by_hand)] == [("left", 0, True),
                                                                                      ("right", 400, False)]


def test_rows_with_scale_turned_and_twice_the_same():
    """What `gi` has unpacked already, as the child gets it."""
    def monitor(name, wide, high):
        return (name, "DEL", "U2720Q", "1"), [("m", wide, high, 60.0, 2.0, [], {"is-current": True})], {}
    rows = from_mutter((1, [monitor("DP-1", 3840, 2160), monitor("DP-2", 1920, 1080)],
                        [(0, 0, 2.0, 0, True, [("DP-1", "DEL", "U2720Q", "1")], {}),
                         (1920, 0, 1.0, 1, False, [("DP-2", "DEL", "U2720Q", "1")], {})], {"layout-mode": 1}))
    assert [(row["name"], row["w"], row["h"]) for row in rows] == [("Dell (DP-1)", 1920, 1080),
                                                                   ("Dell (DP-2)", 1080, 1920)]


def test_who_has_the_pointer():
    """What Mutter says about Deskflow's sessions, and a GNOME Shell that goes without a word about them."""
    capture = Capture()

    def heard(member, body=(), path="/u1", interface=f"{NAME}.Session"):
        capture._heard(Message(message_type=MessageType.SIGNAL, path=path, interface=interface, member=member,
                               signature="s" * len(body), body=list(body)))
        return capture.state
    assert heard("ZonesChanged") is None and heard("Activated") is True
    heard("Activated", path="/u2")
    assert heard("Deactivated") is True and heard("Closed", path="/u2") is False
    heard("Activated")
    assert heard("NameOwnerChanged", ["org.gnome.Other", ":1.5", ""], "/", "org.freedesktop.DBus") is True
    assert heard("NameOwnerChanged", [NAME, ":1.5", ""], "/", "org.freedesktop.DBus") is False
