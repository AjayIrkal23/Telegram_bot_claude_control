"""The PC's end of the direct path by itself (`rtc.Peer`, contracts 14.3): what it says and what it passes on."""
import os
import subprocess

import pytest
from test_screen_rtc import NOBODY, PARTS, direct
from test_screen_world import CHILD, PYTHON, needs

pytestmark = [needs(PYTHON), direct]

HEAD = """
import sys, time, uuid
sys.path.insert(0, sys.argv[1])
from vpc.screen import rtc
from vpc.screen.loop import GLib
rtc.Gst.init(None)
said = []
peer = rtc.Peer(said.append, print, print, print, stun=None)

def heard(wait=0.1):
    end = time.monotonic() + wait
    while time.monotonic() < end:
        GLib.MainContext.default().iteration(False)
        time.sleep(0.002)
    found, said[:] = list(said), []
    return found
"""
LATE = """
_, message = rtc.GstSdp.SDPMessage.new_from_text("v=0\\r\\ns=-\\r\\n")
answer = rtc.GstWebRTC.WebRTCSessionDescription.new(rtc.GstWebRTC.WebRTCSDPType.ANSWER, message)
late = type("Promise", (), {"get_reply": lambda _: type("Reply", (), {"get_value": lambda *_: answer})()})()
peer._bin.emit("on-ice-candidate", 0, "candidate:1")
assert heard() == [{"mline": 0, "candidate": "candidate:1"}]        # so it is heard while the path is wanted
peer._bin.emit("on-ice-candidate", 0, "candidate:2")               # still on its way to the main loop
peer.close()
peer._answer(late)
peer.candidate(0, "candidate:3")
assert heard() == [], said
"""
UNKNOWN = """
def hidden():                                                       # as a browser hides its own address
    return f"candidate:1 1 udp 2113937151 {uuid.uuid4()}.local 46349 typ host"

assert peer.offer(sys.argv[2] + f"a={hidden()}\\r\\n")              # in the offer, or sent after it
peer.candidate(0, hidden())
found = heard(2.5)
assert any("candidate" in one for one in found), found
"""
NAMES = """
import socket
from types import SimpleNamespace
passed, asked = [], []
peer._bin = SimpleNamespace(emit=lambda _, mline, text: passed.append(text.split()[4]))

def lookup(name, *_, **__):
    asked.append(name)
    time.sleep(0.05)
    if name != "4a1f.local":
        raise OSError(name)
    return [(socket.AF_INET6, 2, 17, "", ("fe80::1", 0, 0, 2)), (socket.AF_INET, 2, 17, "", ("192.168.1.30", 0))]

def give(address):
    peer.candidate(0, f"candidate:1 1 udp 2113937151 {address} 46349 typ host")

socket.getaddrinfo = lookup
for address in ("4a1f.local", "192.168.1.20", "fd00::7", "evil.example.com", "203.0.113.9", "gone.local"):
    give(address)
peer.candidate(0, "candidate:1 1")
heard(0.5)
assert sorted(passed) == sorted(["192.168.1.20", "fd00::7", "203.0.113.9", "192.168.1.30"]), passed
assert sorted(asked) == ["4a1f.local", "gone.local"], asked
for number in range(50):
    give(f"{number}.local")
heard(0.5)
assert len(asked) == rtc.LOOKUPS, len(asked)                       # a stranger cannot start them without end
peer._lookups, passed[:] = 0, []
give("4a1f.local")
peer.close()
heard(0.3)
assert passed == [], passed
"""
STUN = """
import socket
asked, slow = [], sys.argv[3] == "silent"

def lookup(name, *_, **__):
    asked.append(name)
    if slow:
        time.sleep(20)                                              # a name server that does not answer
    return [(socket.AF_INET6, 2, 17, "", ("2001:db8::7", 0, 0, 0)), (socket.AF_INET, 2, 17, "", ("192.0.2.7", 0))]

socket.getaddrinfo = lookup
peer = rtc.Peer(said.append, print, print, print)
assert peer.offer(sys.argv[2])
found = heard(2.5)
assert any("candidate" in one for one in found), found              # our own addresses do not wait for it
assert asked == ["stun.cloudflare.com"], asked
knows = peer._bin.get_property("stun-server")
assert knows == (None if slow else "stun://192.0.2.7:3478"), knows  # never a name: GStreamer would look it up itself
began = time.monotonic()
peer.close()
assert time.monotonic() - began < 1                                 # and the main loop would wait for that here
"""
LEFT = """
import os

def files():
    return len(os.listdir("/proc/self/fd"))

def offers(count):
    for _ in range(count):
        one = rtc.Peer(said.append, print, print, print, stun=None)
        assert one.offer(sys.argv[2])
        end = time.monotonic() + 5
        while not heard() and time.monotonic() < end:
            pass
        heard(0.3)                                                  # its sockets are open by now
        one.close()

peer.close()
offers(1)
heard(1)
before = files()
offers(6)
end = time.monotonic() + 5
while files() > before + 5 and time.monotonic() < end:
    heard()
assert files() <= before + 5, (before, files())
rtc.IN_TIME = 0.5
one = rtc.Peer(said.append, print, print, print, stun=None)
assert one.offer(sys.argv[2]) and heard(1.5) and one._pipe is None   # nobody came: it ends by itself
"""
ODD = """
assert peer.offer(sys.argv[2].replace("s=-", "s=\\ud800")) is False
assert peer.offer(sys.argv[2] + "\\0") in (True, False)
for text in ("candidate:1 1 udp 1 192.0.2.1 9 typ \\ud800", "candidate:1 1 udp 1 \\ud800.local 9 typ host", "\\0", ""):
    peer.candidate(0, text)
"""
PARTS_THERE = """
from vpc.screen import cards, encode
from vpc.screen.recipes import recipes
rtc.Gst.debug_set_default_threshold(0)
cards.soon = lambda call: print("all there", file=sys.stderr, flush=True)
find = rtc.Gst.ElementFactory.find
cards.Gst = type("Gst", (), {"ElementFactory": type("Factories", (), {
    "find": staticmethod(lambda name: None if name.startswith("nv") else find(name))})})     # this is what takes so long
rtc.Gst.debug_set_threshold_from_string("GST_PLUGIN_LOADING:4", True)
cards.idle_cards, ours = lambda: [2, 1, 0], cards.Cards()
ours._load()
assert ours.idle() == [2, 1, 0]                                     # known once they are ready, without asking again
for one in recipes(["avc1.42C028", "avc1.640028", "vp8", "jpeg"], encode.installed(), 4000, lambda: []):
    if not one.card:
        rtc.Gst.parse_launch("appsrc ! " + one.chain.format(kbit=1000, tenth=100, fifth=200, w=640, h=360) + " ! appsink")
assert peer.offer(sys.argv[2])
end = time.monotonic() + 8
while not any("candidate" in one for one in heard()):
    assert time.monotonic() < end
"""
END = """
import os
os._exit(0)
"""


@pytest.fixture(scope="module")
def registry(tmp_path_factory):
    """GStreamer looks through all its plugins for a new home, which takes seconds: once for all tests here."""
    return {"GST_REGISTRY": str(tmp_path_factory.mktemp("gst") / "registry.bin")}


def run(script, registry, *arguments, before=()):
    """Ends like the child: Python cannot take itself apart while a thread of GStreamer still calls it."""
    done = subprocess.run([*before, PYTHON, "-I", "-c", HEAD + script + END, str(CHILD.parents[2]), *arguments],
                          env=os.environ | PARTS | registry, capture_output=True, text=True, timeout=60)
    assert done.returncode == 0, done.stderr[-3000:]
    return done.stderr


def test_nothing_of_a_path_that_was_given_up_reaches_the_app(registry):
    """An answer or an address of the old path, taken for that of the new offer, would break the new one."""
    run(LATE, registry)


def test_an_address_that_nobody_knows_does_not_hold_up_our_own(registry):
    """Browsers give a `.local` name for their own address. Looking it up must not take the time the path has."""
    run(UNKNOWN, registry, "\r\n".join(NOBODY))


def test_only_numbers_reach_gstreamer_and_only_local_names_are_looked_up(registry):
    """A name is looked up beside the path and passed on as its number. Other names are never asked for: a stranger
    could choose which."""
    run(NAMES, registry)


@pytest.mark.parametrize("server", ["silent", "answers"])
def test_the_name_of_the_stun_server_holds_up_nothing(registry, server):
    """At home the path needs no server. While the internet is away nobody answers for its name, and GStreamer 1.20
    waits for that in the thread that `close` waits for: the main loop stood still until the watchdog ended the child."""
    run(STUN, registry, "\r\n".join(NOBODY), server)


def test_offers_leave_nothing_behind(registry):
    """Each kept its whole agent: 46 files, and with the usual limit of 1024 the 20th offer ended the child."""
    run(LEFT, registry, "\r\n".join(NOBODY))


def test_nothing_waits_until_the_cards_are_loaded(registry):
    """GStreamer loads one part at a time (`cards.py`). What the encoders and the path need has to be there before NVIDIA's
    part, or they stand still for those seconds, and the path has only four."""
    before, there, after = run(PARTS_THERE, registry, "\r\n".join(NOBODY)).partition("all there")
    assert there and " loaded" in before
    assert not [line for line in after.splitlines() if " loaded" in line]


def test_half_characters_and_zeros(registry):
    """JSON can carry them, GStreamer cannot take them."""
    run(ODD, registry, "\r\n".join(NOBODY))
