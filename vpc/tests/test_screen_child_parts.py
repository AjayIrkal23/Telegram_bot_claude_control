"""Two parts of the child for GNOME on Wayland that need no GNOME Shell, on a bus of their own: who has mouse and
keyboard, and that the last picture is not lost between GStreamer's thread and the main loop."""
import subprocess
from pathlib import Path

from test_screen_world import PYTHON, needs

pytestmark = needs(PYTHON, "dbus-run-session")
ROOT = Path(__file__).resolve().parents[2]
SCREEN = f"""
import sys
sys.path.insert(0, {str(ROOT)!r})
import os, types
from vpc.screen import mutter
from vpc.screen.desktop import Desktop
from gi.repository import Gio, GLib
desktop = Desktop()
desktop.shortcut = lambda *_: ["<Super><Shift>Escape"]
shown = []
screen = mutter.Screen(desktop, "screen", 30, lambda raw: shown.append(raw.name), None, None, True, None, None)
"""

CAPTURE = SCREEN + """
shell = Gio.DBusConnection.new_for_address_sync(os.environ["DBUS_SESSION_BUS_ADDRESS"],
    Gio.DBusConnectionFlags.AUTHENTICATION_CLIENT | Gio.DBusConnectionFlags.MESSAGE_BUS_CONNECTION, None, None)
shell.call_sync("org.freedesktop.DBus", "/org/freedesktop/DBus", "org.freedesktop.DBus", "RequestName",
                GLib.Variant("(su)", (mutter.CAPTURE, 0)), None, 0, 5000, None)
loop = GLib.MainLoop()
for one, signal in ((1, "Disabled"), (2, "Activated"), (2, "Disabled"), (3, "Activated"), (3, "Closed"),
                    (4, "Activated"), (4, "Deactivated"), (1, "Activated")):
    shell.emit_signal(None, f"/session/{one}", f"{mutter.CAPTURE}.Session", signal, None)
    shell.flush_sync(None)
    GLib.timeout_add(100, loop.quit)
    loop.run()
    print(screen.hands.captured)
"""

PICTURES = SCREEN + """
waiting = []
mutter.soon = lambda call, *args: waiting.append(call)
def main_loop():
    while waiting:
        waiting.pop(0)()
class Picture:
    def __init__(self, buffer, size):
        self.name, self.size = buffer.name, size
        if self.name == "second":
            main_loop()                             # it gets its turn while GStreamer's thread is in here
mutter.Raw = Picture
one = types.SimpleNamespace
def sample(name):
    buffer = one(name=name, get_size=lambda: 8 * 8 * 4)
    caps = one(get_structure=lambda _: one(get_value={"width": 8, "height": 8}.get))
    screen._sample(one(emit=lambda _: one(get_caps=lambda: caps, get_buffer=lambda: buffer)), screen._turn)
sample("first")
sample("second")
main_loop()
sample("third")
main_loop()
print(*shown)
"""


def child(code: str) -> list[str]:
    done = subprocess.run(["dbus-run-session", "--", PYTHON, "-I", "-c", code], capture_output=True, text=True,
                          timeout=60)
    assert done.returncode == 0, done.stderr
    return done.stdout.split("\n")[:-1]


def test_a_capture_that_ends_in_any_way_gives_mouse_and_keyboard_back():
    """Else the next input presses Super+Shift+Escape, and the program in front gets an Escape."""
    #                     unknown  holds   disabled  holds  closed   holds   let go   holds
    assert child(CAPTURE) == ["True", "True", "False", "True", "False", "True", "False", "True"]


def test_the_last_picture_is_shown():
    assert child(PICTURES) == ["first second third"]
