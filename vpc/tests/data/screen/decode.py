"""Looks into encoded pictures. As a program: /usr/bin/python3 decode.py <codec> <x> <y> [<x> <y> …] reads pictures from
standard input, each behind its length in 4 bytes, and prints for each the colours at those places (0 to 1) as JSON."""
import json
import struct
import sys

import gi

gi.require_version("Gst", "1.0")
from gi.repository import Gst  # noqa: E402

Gst.init(None)
HOW = {"vp8": ("video/x-vp8", "vp8dec"), "jpeg": ("image/jpeg", "jpegdec")}
H264 = "video/x-h264,stream-format=byte-stream,alignment=au", "h264parse ! avdec_h264 max-threads=1"


def shown(codec, pictures, places):
    """For each picture: its size and [red, green, blue] at each place."""
    caps, decoder = HOW.get(codec, H264)
    pipe = Gst.parse_launch(f"appsrc name=in format=time do-timestamp=true is-live=true caps={caps} ! {decoder} ! "
                            "videoconvert ! video/x-raw,format=BGRx ! appsink name=out sync=false")
    pipe.set_state(Gst.State.PLAYING)
    found = []
    for data in pictures:
        pipe.get_by_name("in").emit("push-buffer", Gst.Buffer.new_wrapped(data))
        sample = pipe.get_by_name("out").emit("try-pull-sample", 3 * Gst.SECOND)
        if sample is None:
            found.append(None)
            continue
        about, buffer = sample.get_caps().get_structure(0), sample.get_buffer()
        wide, high = about.get_value("width"), about.get_value("height")
        seen = buffer.extract_dup(0, buffer.get_size())
        spots = [(int(y * (high - 1)) * wide + int(x * (wide - 1))) * 4 for x, y in places]
        found.append({"size": [wide, high], "colours": [list(seen[at:at + 3][::-1]) for at in spots]})
    pipe.set_state(Gst.State.NULL)
    return found


def main():
    data, pictures = sys.stdin.buffer.read(), []
    while data:
        size, = struct.unpack(">I", data[:4])
        pictures.append(data[4:4 + size])
        data = data[4 + size:]
    numbers = [float(one) for one in sys.argv[2:]]
    print(json.dumps(shown(sys.argv[1], pictures, list(zip(numbers[::2], numbers[1::2])))))


if __name__ == "__main__":
    main()
