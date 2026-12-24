"""A PC at which others work, with the real child on a private X server (ui-screen.md 5, contracts 14.4)."""
import subprocess
import time
from pathlib import Path

from test_screen_world import PYTHON, XVFB, Desktop, needs, until

pytestmark = needs(XVFB, PYTHON, "dbus-daemon", "pipewire")
SCREEN = {"monitor": "screen", "codecs": ["vp8"]}
ANOTHER_TOOL = """
import time
from vpc.screen.xlib import *
d = connect()
for n in range(5):
    TEST.XTestFakeMotionEvent(d, -1, 300 + n, 300, 0)
    X.XSync(d, 0)
    time.sleep(0.05)
"""


def test_somebody_sits_at_a_shared_pc():
    """Looking only, a notice, and the first tap on Take control shows that somebody works there."""
    with Desktop(x11=XVFB, screen="1280x720") as desk:
        window, services = desk.window(), desk.services("notes", "session")
        viewer = desk.viewer(**SCREEN, view_only=True, notice=True)
        assert viewer.wait("control")["reason"] == "view_only"
        viewer.picture()
        assert "watching" in until(lambda: services.lines(call="Notify"))[0]["args"][4]
        assert viewer.wait("presence")["local_input"] is False
        viewer.send("tap", code="KeyA")
        other = desk.viewer(**SCREEN)           # his second device is not somebody at the desk
        other.picture()
        for step in range(20):
            other.send("mv", x=0.3 + step / 100, y=0.5)
            time.sleep(0.05)
        time.sleep(1.2)
        assert not viewer.of("presence", local_input=True) and not window.lines(ev="key")
        subprocess.run([PYTHON, "-c", ANOTHER_TOOL], env=desk.env, cwd=Path(__file__).resolve().parents[2], check=True)
        viewer.wait("presence", local_input=True)       # another remote tool, while nobody of us put anything in
        viewer.send("take_control")
        assert viewer.wait("control", reason="local_user")["granted"] is False
        viewer.send("tap", code="KeyA")
        viewer.send("take_control")
        viewer.wait("control", granted=True)
        assert not window.lines(ev="key")
        viewer.send("tap", code="KeyB")
        until(lambda: [one["name"] for one in window.lines(ev="key", down=True)] == ["b"])
        viewer.end()
        assert "Nobody" in until(lambda: services.lines(call="Notify")[1:])[0]["args"][4]
