"""/usr/bin/python3 -I first.py: a viewer's first seconds on this PC with its real encoders. One JSON line: when the first
picture came and the card was ready, how long the main loop stood still at most, and which encoders made the pictures."""
import json
import os
import subprocess
import sys
import threading
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[4]))
os.environ.setdefault("CUDA_DEVICE_ORDER", "PCI_BUS_ID")

from vpc.screen import encode, recipes  # noqa: E402
from vpc.screen.encode import Gst, Raw  # noqa: E402
from vpc.screen.loop import GLib, later  # noqa: E402
from vpc.screen.video import Video  # noqa: E402

Gst.init(None)
if not recipes.awake() or not any(name.startswith("nvh264") for name in encode.installed()):
    print("no card")
    sys.exit()
SLOW = 1.5                                      # seconds, as while other programs wake the cards
run, play, opened = subprocess.run, encode.Encoder._play, []
subprocess.run = lambda *args, **more: (time.sleep(SLOW), run(*args, **more))[1]                  # nvidia-smi


def slowly(encoder) -> bool:
    if not encoder._recipe.card:
        return play(encoder)
    time.sleep(SLOW)
    if encoder._asked:
        wrong.append("a picture went into an encoder that is not open")
    opened.append(encoder)
    return len(opened) > 1 and play(encoder)    # a card takes only so many at once: the first one is refused


def closes(encoder) -> None:
    if encoder._recipe.card and threading.current_thread() is threading.main_thread():
        wrong.append("a card was closed on the main loop")
    end(encoder)


def refused(one, why) -> None:
    why == "the encoder does not start" or wrong.append(f"the next one was tried only after: {why}")
    fail(one, why)


wrong, end, fail = [], encode.Encoder._end, Video._failed
encode.Encoder._play, encode.Encoder._end, Video._failed = slowly, closes, refused
SIZE, CODECS, loop = (1280, 720), ["avc1.42C028", "avc1.640028"], GLib.MainContext.default()
began, said, keys, used = time.monotonic(), {"stood": 0.0}, [], []


def since() -> float:
    return round(time.monotonic() - began, 3)


def came(_kind, key, seq, _ms, _data):
    said.setdefault("first", since())
    if key:
        keys.append(key)
        used.append(video._encoder._kind)
        if used[-1].startswith("nv"):
            said["ready"] = since()
    video.ack(seq)


video = Video(encode.encoders, later, time.monotonic, came, lambda _: None,
              {"codecs": CODECS, "about": {}, "maxw": 1280, "fps": 30, "kbit": 4000}, print)
last, number = time.monotonic(), 0
while "ready" not in said and since() < 90:
    number += 1
    if number % 30 == 1:
        video.picture(Raw(Gst.Buffer.new_wrapped(bytes([number % 200, 90, 40, 0]) * (SIZE[0] * SIZE[1])), SIZE))
    loop.iteration(False)
    time.sleep(0.001)
    now = time.monotonic()
    said["stood"], last = round(max(said["stood"], now - last), 3), now
start = time.monotonic()
encode.encoders(CODECS, Raw(Gst.Buffer.new_wrapped(bytes(SIZE[0] * SIZE[1] * 4)), SIZE), 1280, 30, 4000, print)[0](
    print, print).stop()
print(json.dumps(said | {"keys": keys, "encoders": used, "again": round(time.monotonic() - start, 3), "wrong": wrong}),
      flush=True)
os._exit(0)
