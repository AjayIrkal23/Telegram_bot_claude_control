"""The two lines of a conversation at the PC (SPEC talk 5.2): the direct one with `webrtcbin` on the other end, and the
frames of the socket, also broken ones."""
# ruff: noqa: F811  (the world's fixtures, imported and then asked for by name)
import json
import subprocess
import threading
import time

from test_screen_world import PYTHON, until
from test_talk_world import CALLER, CHILD, NEEDS, NO_STUN, child, opened, room, services  # noqa: F401

from vpc.talk.wire import pack, unpack

pytestmark = NEEDS


def test_voice_flows_over_the_direct_line_alone(room, services, child):
    """The socket carries only text: his voice goes over the direct line, and the room comes back on it."""
    one = child(rtc=True, patch=NO_STUN)
    caller = subprocess.Popen([PYTHON, "-I", "-B", str(CALLER)], env=room.env, stdin=subprocess.PIPE,
                              stdout=subprocess.PIPE)
    got, up, turn = [], threading.Event(), threading.Lock()

    def tell(**what):
        with turn:
            caller.stdin.write(json.dumps(what).encode() + b"\n")
            caller.stdin.flush()

    def from_caller():
        for line in caller.stdout:
            message = json.loads(line)
            if "rtc" in message:
                one.app("rtc", **message["rtc"])
            elif "open" in message:
                up.set()
            else:
                got.append(bytes.fromhex(message["got"]))

    def to_caller():
        sent = 0
        while caller.poll() is None and one.process.poll() is None:
            for message in one.of("rtc")[sent:]:
                sent += 1
                tell(rtc={name: value for name, value in message.items() if name not in ("t", "at")})
            time.sleep(0.02)
    try:
        for job in (from_caller, to_caller):
            threading.Thread(target=job, daemon=True).start()
        assert up.wait(8), "the direct line did not open"
        opened(one, room)
        time.sleep(0.5)                                         # the tail of the tone
        since = time.monotonic()
        for number, packet in enumerate(room.packets(), 1):
            tell(send=pack(number, [packet]).hex())
            time.sleep(0.02)
        until(lambda: room.ear.since(since), what="his voice in the room, over the direct line alone")
        until(lambda: any(heard["seq"] >= 90 and heard["via"] == "direct" for heard in one.of("heard")),
              what="heard over the direct line")
        until(lambda: any(unpack(message) for message in got), what="the room over the direct line")
    finally:
        caller.kill()
        caller.wait()


def test_without_the_direct_line_an_offer_is_answered_with_no_rtc_and_it_goes_on(room, services, child):
    one = child()
    one.app("rtc", type="offer", sdp="v=0\r\n")
    error = until(lambda: one.of("error"))[0]
    assert error["code"] == "no_rtc" and error["msg"]
    opened(one, room)
    assert not one.of("closed")


def test_broken_frames_break_nothing(room, services, child):
    one = child(rtc=True, patch=NO_STUN)
    opened(one, room)
    for kind, payload in ((0, b"{nonsense"), (0, b"[1, 2]"), (2, b"\0" * 40), (2, b""), (3, b"null"), (9, b"x")):
        one.write(kind, payload)
    one.app("rtc", type="offer", sdp=5)
    one.app("heard", seq="many")
    one.app("nothing")
    time.sleep(0.5)
    assert one.state()["phase"] == "open" and room.recordings.now() == 1
    one.app("end")
    assert one.closed() == "ended"


def test_an_input_that_is_no_config_ends_it(room):
    done = subprocess.run([PYTHON, "-I", "-B", str(CHILD)], input=b"\0\0\0\x02\0{}", env=room.env,
                          capture_output=True, timeout=30)
    assert done.returncode and b"config" in done.stderr and not done.stdout


ALONE = """
import sys
sys.path.insert(0, sys.argv[1])
from vpc.talk.line import Voice
from vpc.screen import rtc

class Channel:
    def __init__(self, label):
        self.label, self.waiting, self.sent = label, 0, []
    def get_property(self, name):
        return {"label": self.label, "buffered-amount": self.waiting, "ready-state": rtc.OPEN}[name]
    def connect(self, *_):
        pass
    def emit(self, _signal, data):
        self.sent.append(data.get_data())

voice = Voice.__new__(Voice)
voice._over, voice._channels, voice._message = False, {}, print
for label in ("video", "ctl", "move", "voice", "voice"):
    voice._channel(Channel(label))
assert list(voice._channels) == ["voice"], voice._channels
channel = voice._channels["voice"]
assert voice.toss(b"a") and channel.sent == [b"a"]
channel.waiting = 4001
assert not voice.toss(b"b") and channel.sent == [b"a"]
"""


def test_only_the_channel_voice_is_taken_and_nothing_is_added_to_what_waits():
    done = subprocess.run([PYTHON, "-I", "-B", "-c", ALONE, str(CHILD.parents[2])], capture_output=True, text=True,
                          timeout=60)
    assert done.returncode == 0, done.stderr[-2000:]
