"""/usr/bin/python3 -I encoders.py: every encoder of this PC with a moving block, one JSON line for each recipe."""
import json
import re
import sys
import time
from pathlib import Path

sys.path[:0] = [str(Path(__file__).resolve().parents[4]), str(Path(__file__).resolve().parent)]
from decode import shown  # noqa: E402

from vpc.screen import encode  # noqa: E402
from vpc.screen.encode import Gst, Raw  # noqa: E402
from vpc.screen.loop import GLib  # noqa: E402

Gst.init(None)
SIZE = (1280, 720)
DARK, LIGHT = 0x1F, 0xD8
loop = GLib.MainContext.default()


def picture(number):
    """Dark ground with a light block that moves."""
    row = bytes([DARK, DARK, DARK, 0]) * SIZE[0]
    lit = bytearray(row)
    lit[400:1600] = bytes([LIGHT, LIGHT, LIGHT, 0]) * 300
    top = 100 + number * 8
    return Raw(Gst.Buffer.new_wrapped(row * top + bytes(lit) * 200 + row * (SIZE[1] - top - 200)), SIZE)


def until(there, seconds=5.0):
    end = time.monotonic() + seconds
    while not there() and time.monotonic() < end:
        loop.iteration(False)
        time.sleep(0.0005)


def run(recipe):
    came, failures, times = [], [], []
    encoder = encode.Encoder(recipe, picture(0), 1280, 30, 2000, lambda *got: came.append(got), failures.append)
    for number in range(15):
        began, before = time.monotonic(), len(came)
        encoder.push(picture(number), number in (0, 10))
        until(lambda before=before: len(came) > before or failures)
        times.append((time.monotonic() - began) * 1000)
        if number == 5:
            encoder.rate(800)
    encoder.stop()
    if failures or len(came) != 15:
        return {"failed": str(failures or f"{len(came)} pictures")[:200]}
    last = shown(came[0][1], [one[2] for one in came], [(0.02, 0.02), (0.2, 0.5)])[-1]
    return {"keys": [at for at, one in enumerate(came) if one[0]], "codec": came[0][1], "size": encoder.size,
            "bytes": [len(one[2]) for one in came], "ms": round(sorted(times[1:])[7], 1),
            "greys": [colour[1] for colour in last["colours"]]}


for codecs in (["avc1.42C028", "avc1.640028"], ["vp8"], ["jpeg"]):
    for recipe in encode.recipes(codecs, encode.installed(), 2000):
        name = re.search(r"(\w+) name=enc", recipe.chain)[1]
        print(json.dumps({"name": name, "cbr": "rate-control=cbr" in recipe.chain, "turns": recipe.turns,
                          "smooth": recipe.smooth} | run(recipe)), flush=True)
