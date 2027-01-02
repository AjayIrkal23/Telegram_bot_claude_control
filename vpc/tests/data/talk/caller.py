"""The app's side of the direct line (SPEC talk 5.2) with webrtcbin: /usr/bin/python3 -I -B caller.py. Lines of JSON
both ways. In: {"rtc": {…}} from the child, {"send": hex} over `voice`. Out: {"rtc": {…}} for the child, {"open": true},
{"got": hex}.

With `--packets <n>` it prints n Opus packets of 20 ms of a tone as hex, one a line, and ends."""
import array
import json
import math
import os
import sys
from pathlib import Path

import gi

gi.require_version("Gst", "1.0")
gi.require_version("GstSdp", "1.0")
gi.require_version("GstWebRTC", "1.0")
from gi.repository import GLib, Gst, GstSdp, GstWebRTC  # noqa: E402

sys.path.insert(0, str(Path(__file__).resolve().parents[4]))
from vpc.screen.ice import prepare  # noqa: E402

Gst.init(None)


def packets(count: int) -> None:
    samples = array.array("h", (int(9000 * math.sin(2 * math.pi * 500 * at / 16000)) for at in range(count * 320)))
    pipe = Gst.parse_launch(
        "appsrc name=in format=time caps=audio/x-raw,format=S16LE,layout=interleaved,rate=16000,channels=1 ! "
        "opusenc audio-type=voice bitrate=24000 ! appsink name=out sync=false")
    pipe.set_state(Gst.State.PLAYING)
    buffer = Gst.Buffer.new_wrapped(samples.tobytes())
    buffer.pts, buffer.duration = 0, count * 20_000_000
    pipe.get_by_name("in").emit("push-buffer", buffer)
    pipe.get_by_name("in").emit("end-of-stream")
    out = pipe.get_by_name("out")
    while sample := out.emit("pull-sample"):
        data = sample.get_buffer()
        print(data.extract_dup(0, data.get_size()).hex())
    pipe.set_state(Gst.State.NULL)


def out(**what) -> None:
    sys.stdout.write(json.dumps(what) + "\n")
    sys.stdout.flush()


def answered(line: bytes) -> None:
    message = json.loads(line)
    if "send" in message:
        channel.emit("send-data", GLib.Bytes.new(bytes.fromhex(message["send"])))
    elif message["rtc"].get("type") == "answer":
        _, answer = GstSdp.SDPMessage.new_from_text(message["rtc"]["sdp"])
        answer = GstWebRTC.WebRTCSessionDescription.new(GstWebRTC.WebRTCSDPType.ANSWER, answer)
        pc.emit("set-remote-description", answer, Gst.Promise.new())
    else:
        pc.emit("add-ice-candidate", message["rtc"]["mline"], message["rtc"]["candidate"])


def offered(promise, _):
    reply = promise.get_reply()                 # kept: the offer lies in it, and Python would free both
    offer = reply.get_value("offer")
    pc.emit("set-local-description", offer, Gst.Promise.new())
    out(rtc={"type": "offer", "sdp": offer.sdp.as_text()})


rest = b""


def read(source, _):
    global rest
    data = os.read(source, 65536)           # not readline: it would keep lines back that nothing wakes us for
    if not data:
        loop.quit()
        return False
    *lines, rest = (rest + data).split(b"\n")
    for line in lines:
        answered(line)
    return True


if sys.argv[1:2] == ["--packets"]:
    packets(int(sys.argv[2]))
    sys.exit(0)

loop = GLib.MainLoop()
pipe, pc = Gst.Pipeline.new(None), Gst.ElementFactory.make("webrtcbin", None)
pc.set_property("bundle-policy", GstWebRTC.WebRTCBundlePolicy.MAX_BUNDLE)
prepare(pc)                                     # else each test asks the router of this network for open ports
pipe.add(pc)
pc.connect("on-ice-candidate", lambda _, mline, text: out(rtc={"mline": mline, "candidate": text}))
pipe.set_state(Gst.State.READY)
channel = pc.emit("create-data-channel", "voice", Gst.Structure.new_from_string("o,ordered=false,max-retransmits=0"))
channel.connect("on-open", lambda _: out(open=True))
channel.connect("on-message-data", lambda _, data: out(got=data.get_data().hex()))
pipe.set_state(Gst.State.PLAYING)
pc.emit("create-offer", None, Gst.Promise.new_with_change_func(offered, None))
GLib.io_add_watch(sys.stdin.fileno(), GLib.PRIORITY_DEFAULT, GLib.IOCondition.IN | GLib.IOCondition.HUP, read)
loop.run()
pipe.set_state(Gst.State.NULL)
