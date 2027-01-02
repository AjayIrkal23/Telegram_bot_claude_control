"""The direct path (contracts 14.3): two ends of WebRTC on this PC, one of them the real child. What the app sends has
to work over `ctl` and `move` exactly as over the socket (contracts 14.4)."""
import glob
import json
import os
import signal
import subprocess
import threading
import time

import pytest
from test_screen_world import DATA, PYTHON, TOOLS, XVFB, Desktop, needs, until

pytestmark = needs(XVFB, PYTHON, "dbus-daemon", "pipewire")
# The parts of the direct path (gstreamer1.0-nice, gir1.2-gst-plugins-bad-1.0): installed, or unpacked with the tools.
_LIBS = f"{TOOLS}/rtc/usr/lib/x86_64-linux-gnu"
PARTS = ({"GST_PLUGIN_PATH": f"{_LIBS}/gstreamer-1.0", "GI_TYPELIB_PATH": f"{_LIBS}/girepository-1.0"}
         if os.path.isdir(_LIBS) else {})
direct = pytest.mark.skipif(
    not all(any(glob.glob(f"{root}/{part}") for root in ("/usr/lib/*", _LIBS))
            for part in ("gstreamer-1.0/libgstnice.so", "girepository-1.0/GstWebRTC-1.0.typelib")),
    reason=f"not here: gstreamer1.0-nice, gir1.2-gst-plugins-bad-1.0 (install, or apt-get download and dpkg -x to "
           f"{TOOLS}/rtc)")
NOBODY = ["v=0", "o=- 1 1 IN IP4 0.0.0.0", "s=-", "t=0 0", "m=application 9 UDP/DTLS/SCTP webrtc-datachannel",
          "c=IN IP4 0.0.0.0", "a=ice-ufrag:abcd", "a=ice-pwd:abcdefghijklmnopqrstuvwx",
          "a=fingerprint:sha-256 " + ":".join(["AA"] * 32), "a=setup:actpass", "a=mid:0", "a=sctp-port:5000", ""]


class Browser:
    """Offers the direct path to a viewer's child."""

    def __init__(self, viewer):
        self.viewer, self.said, self.pictures, self.open, self.closed = viewer, [], [], [], []
        self.process = subprocess.Popen([PYTHON, str(DATA / "browser.py")], env=os.environ | PARTS,
                                        stdin=subprocess.PIPE, stdout=subprocess.PIPE, text=True)
        threading.Thread(target=self._read, daemon=True).start()
        threading.Thread(target=self._signal, daemon=True).start()

    def _read(self):
        for line in self.process.stdout:
            message = json.loads(line)
            if "rtc" in message:
                self.viewer.send("rtc", **message["rtc"])
            for name in ("open", "closed"):
                getattr(self, name).extend([message[name]] if name in message else [])
            self.said += [message["said"]] if "said" in message else []
            self.pictures += [message["picture"]] if "picture" in message else []

    def _signal(self):
        done = 0
        while self.process.poll() is None:
            told = self.viewer.of("rtc")
            for one in told[done:]:
                self.tell(rtc={name: value for name, value in one.items() if name not in ("t", "at")})
            done = len(told)
            time.sleep(0.005)

    def tell(self, **what):
        try:
            self.process.stdin.write(json.dumps(what) + "\n")
            self.process.stdin.flush()
        except BrokenPipeError:
            pass

    def send(self, t, channel="ctl", **fields):
        self.tell(send=channel, message={"t": t, **fields})

    def of(self, t):
        return [one for one in self.said if one["t"] == t]

    def end(self):
        self.process.kill()
        self.process.wait()


@pytest.fixture(scope="module")
def registry(tmp_path_factory):
    """GStreamer looks through all its plugins for a new home, which takes seconds: once for all tests here."""
    return {"GST_REGISTRY": str(tmp_path_factory.mktemp("gst") / "registry.bin")}


@pytest.fixture
def desk(registry):
    with Desktop(x11=XVFB, screen="640x480", env=PARTS | registry) as desk:
        yield desk


def both(desk, **config):
    viewer = desk.viewer(**{"monitor": "screen", "codecs": ["vp8"], "rtc": True} | config)
    viewer.picture()
    browser = desk._add(Browser(viewer))
    until(lambda: viewer.of("path"), 10, "the direct path")
    return viewer, browser


@direct
def test_pictures_and_messages_take_the_direct_path(desk):
    window = desk.window()
    viewer, browser = both(desk)
    assert [one["via"] for one in viewer.of("path")] == ["direct"]
    first = until(lambda: browser.pictures)[0]
    assert first["key"] == 1 and first["seq"] == viewer.pictures[-1]["seq"] + 1
    assert browser.of("video")[0]["codec"] == "vp8"                         # said once more, for the new path
    socket, direct = len(viewer.pictures), len(browser.pictures)
    browser.send("mv", "move", x=0.5, y=0.5)
    browser.send("btn", b=0, down=True)
    browser.send("btn", b=0, down=False)
    until(lambda: window.lines(ev="button", down=False))
    until(lambda: len(browser.pictures) > direct)
    assert len(viewer.pictures) == socket                                   # none of them took the socket
    viewer.send("tap", code="KeyA")                                         # which goes on working beside it
    until(lambda: window.lines(ev="key", name="a", down=True))

    told = len(viewer.of("video")), len(viewer.of("control"))
    browser.tell(close="video")                                             # `ctl` is still open: nobody reads it
    assert until(lambda: viewer.of("path", via="relay"), 2)                 # not only once nobody has answered for long
    again = until(lambda: viewer.pictures[socket:])[0]
    assert again["key"] == 1 and again["seq"] > browser.pictures[-1]["seq"]
    until(lambda: len(viewer.of("video")) > told[0] and len(viewer.of("control")) > told[1],
          what="what is said again, over the socket")
    assert viewer.of("video")[-1]["codec"] == "vp8"


@direct
def test_the_phone_leaves_the_wifi(desk):
    """The other end is gone without a word. WebRTC would notice after half a minute; the picture goes on after 3 s."""
    window = desk.window()
    viewer, browser = both(desk)
    until(lambda: browser.pictures)
    browser.send("key", code="ShiftLeft", down=True)
    until(lambda: window.lines(ev="key", name="Shift_L", down=True))
    browser.process.send_signal(signal.SIGSTOP)
    viewer.pictures.clear()
    began = time.monotonic()
    viewer.send("tap", code="KeyA")                                         # something moves
    assert until(lambda: viewer.of("path", via="relay"), 6)
    assert 2 < time.monotonic() - began < 5
    assert until(lambda: viewer.pictures)[0]["key"] == 1
    assert viewer.of("control")[-1]["granted"] is True and viewer.of("cursor")
    until(lambda: window.lines(ev="key", name="Shift_L", down=False))


@direct
def test_a_large_picture_arrives_whole(desk):
    """The ground of the bare X server is a fine pattern (`-retro` in desk.py), which makes a JPEG of several parts."""
    _, browser = both(desk, codecs=["jpeg"])
    picture = until(lambda: browser.pictures)[0]
    assert picture["kind"] == 1 and picture["size"] > 40_000
    assert (picture["starts"], picture["ends"]) == ("ffd8", "ffd9")


@direct
def test_a_long_text_does_not_end_the_direct_path(desk):
    """A channel closes on a message of more than 64 KiB. What he copies on the PC may be longer: it takes the socket."""
    viewer, browser = both(desk)
    text = "ಕನ್ನಡ " * 12_000                                                # each letter is six bytes of JSON
    viewer.send("paste", s=text)
    browser.send("copy")
    assert until(lambda: viewer.of("clip") + browser.of("clip"), what="the text")[0]["text"] == text
    browser.send("give_control")
    until(lambda: [one for one in browser.of("control") if one["reason"] == "view_only"])
    assert [one["via"] for one in viewer.of("path")] == ["direct"]


@pytest.mark.parametrize("path", ["socket", pytest.param("direct", marks=direct)])
def test_the_same_rules_on_both_paths(desk, path):
    """pause, resume, view only, and Face Guard: what the agent cannot see on the direct path the child decides
    alone."""
    window = desk.window()
    if path == "direct":
        viewer, browser = both(desk)
        app, said = browser.send, browser.of
    else:
        viewer = desk.viewer(monitor="screen", codecs=["vp8"])
        viewer.picture()
        app, said = viewer.send, viewer.of
    app("key", code="ShiftLeft", down=True)
    until(lambda: window.lines(ev="key", name="Shift_L", down=True))
    viewer.send("hold", on=True)                                            # the agent, always over the pipe
    until(lambda: window.lines(ev="key", name="Shift_L", down=False), what="the release")
    assert until(lambda: [one for one in said("control") if not one["granted"]])[0]["reason"] == "face_guard"
    if path == "direct":
        app("hold", on=False)                                               # the app may not lift it
    app("take_control")
    app("tap", code="KeyA")
    app("pause")
    until(lambda: viewer.reports)
    app("resume")
    until(lambda: len(viewer.reports) == 2)
    assert [one["t"] for one in viewer.reports] == ["pause", "resume"]
    app("tap", code="KeyA")
    time.sleep(0.4)
    assert not window.lines(ev="key", name="a")
    viewer.send("hold", on=False)
    until(lambda: said("control")[-1]["granted"])
    app("tap", code="KeyB")
    until(lambda: window.lines(ev="key", name="b", down=True))
    app("give_control")
    until(lambda: said("control")[-1]["reason"] == "view_only")


def test_no_direct_path(desk):
    viewer = desk.viewer(monitor="screen", codecs=["vp8"], rtc=False)
    viewer.picture()
    viewer.send("rtc", type="offer", sdp="v=0")
    assert viewer.wait("error")["code"] == "no_rtc"
    other = desk.viewer(monitor="screen", codecs=["vp8"], rtc=True)
    for sdp in ("", "nonsense", None, "v=0\r\n", "x" * 200_000):
        other.said.clear()
        other.send("rtc", type="offer", sdp=sdp)
        assert other.wait("error")["code"] == "no_rtc"
    other.send("rtc", mline=0, candidate="candidate:1 1 UDP 1 192.0.2.1 1 typ host")
    other.send("rtc", mline="x", candidate=5)
    other.picture()
    assert other.process.poll() is None


@direct
def test_an_offer_that_leads_nowhere(desk):
    """The app is gone from the network: after 4 s nothing of it is left, and the socket has gone on all the time."""
    viewer = desk.viewer(monitor="screen", codecs=["vp8"], rtc=True)
    viewer.picture()
    viewer.send("rtc", type="offer", sdp="\r\n".join(NOBODY))
    assert viewer.wait("rtc", type="answer")
    viewer.send("keyframe")
    count = len(viewer.pictures)
    time.sleep(4.5)
    viewer.send("keyframe")
    until(lambda: len(viewer.pictures) > count)
    assert not viewer.of("path") and viewer.process.poll() is None
