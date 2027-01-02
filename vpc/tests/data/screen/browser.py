"""The browser's side of the direct path, with webrtcbin: /usr/bin/python3 browser.py. Lines of JSON both ways.

In:  {"rtc": {…}} from the child, {"send": "ctl"|"move", "message": {…}}, {"close": "video"}, {"end": true}
Out: {"rtc": {…}} for the child, {"open": channel}, {"said": {…}} over ctl,
     {"picture": {kind, key, seq, size, starts, ends}} once all its parts are there"""
import json
import os
import struct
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
loop, channels, waiting = GLib.MainLoop(), {}, {}


def out(**what):
    sys.stdout.write(json.dumps(what) + "\n")
    sys.stdout.flush()


def part(_, data):
    raw = data.get_data()
    assert len(raw) <= 16384, "a part is larger than the contract says"
    number, place, count = struct.unpack("<IHH", raw[:8])
    pieces = waiting.setdefault(number, {})
    pieces[place] = raw[8:]
    if len(pieces) == count:
        whole = b"".join(pieces[at] for at in range(count))
        del waiting[number]
        kind, flags, _, seq, _ = struct.unpack("<BBHII", whole[:12])
        out(picture={"kind": kind, "key": flags & 1, "seq": seq, "size": len(whole) - 12, "starts": whole[12:14].hex(),
                     "ends": whole[-2:].hex()})
        if kind == 1:
            channels["ctl"].emit("send-string", json.dumps({"t": "ack", "seq": seq}))


def heard(_, line):
    message = json.loads(line)
    if "rtc" in message and message["rtc"].get("type") == "answer":
        _, answer = GstSdp.SDPMessage.new_from_text(message["rtc"]["sdp"])
        answer = GstWebRTC.WebRTCSessionDescription.new(GstWebRTC.WebRTCSDPType.ANSWER, answer)
        pc.emit("set-remote-description", answer, Gst.Promise.new())
    elif "rtc" in message:
        pc.emit("add-ice-candidate", message["rtc"]["mline"], message["rtc"]["candidate"])
    elif "send" in message:
        channels[message["send"]].emit("send-string", json.dumps(message["message"]))
    elif "close" in message:
        channels[message["close"]].emit("close")
    else:
        loop.quit()


def offered(promise, _):
    reply = promise.get_reply()                 # kept until the end: the offer lies in it, and Python would free both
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
        heard(None, line)
    return True


pipe, pc = Gst.Pipeline.new(None), Gst.ElementFactory.make("webrtcbin", None)
pc.set_property("bundle-policy", GstWebRTC.WebRTCBundlePolicy.MAX_BUNDLE)
prepare(pc)                                     # else each test asks the router of this network for open ports
pipe.add(pc)
pc.connect("on-ice-candidate", lambda _, mline, text: out(rtc={"mline": mline, "candidate": text}))
pipe.set_state(Gst.State.READY)
for name, how in (("video", ""), ("ctl", ""), ("move", ",ordered=false,max-retransmits=0")):
    options = Gst.Structure.new_from_string("o" + how)
    channels[name] = pc.emit("create-data-channel", name, options)
    channels[name].connect("on-open", lambda _, name=name: out(open=name))
    channels[name].connect("on-close", lambda _, name=name: out(closed=name))
channels["video"].connect("on-message-data", part)
channels["ctl"].connect("on-message-string", lambda _, text: out(said=json.loads(text)))
pipe.set_state(Gst.State.PLAYING)
pc.emit("create-offer", None, Gst.Promise.new_with_change_func(offered, None))
GLib.io_add_watch(sys.stdin.fileno(), GLib.PRIORITY_DEFAULT, GLib.IOCondition.IN | GLib.IOCondition.HUP, read)
loop.run()
pipe.set_state(Gst.State.NULL)
