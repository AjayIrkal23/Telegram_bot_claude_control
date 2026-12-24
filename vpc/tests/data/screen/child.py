"""A child that does what the test tells it: child.py <file> [deaf]. Everything it hears goes into the file, one line of
JSON each, also the end of its input and SIGTERM. {"t": "say", "kind", "message"} makes it say something, {"t":
"picture", "bytes"} send a picture, {"t": "die"} end without a word."""
import json
import os
import signal
import struct
import sys
import threading

turn = threading.Lock()


def note(**what):
    with turn, open(sys.argv[1], "a") as file:
        file.write(json.dumps(what) + "\n")


def send(kind, data):
    with turn:
        sys.stdout.buffer.write(struct.pack(">IB", len(data), kind) + data)
        sys.stdout.buffer.flush()


def ended(*_):
    os.write(2, b"")
    with open(sys.argv[1], "a") as file:
        file.write(json.dumps({"t": "SIGTERM"}) + "\n")
    if "deaf" not in sys.argv:
        os._exit(0)


signal.signal(signal.SIGTERM, ended)
note(t="config", pid=os.getpid(), env={name: os.environ.get(name) for name in ("NO_AT_BRIDGE", "CUDA_DEVICE_ORDER",
                                                                              "XDG_SESSION_TYPE", "SECRET")},
     **json.loads(sys.stdin.readline()))
send(0, json.dumps({"t": "video", "codec": "jpeg", "w": 64, "h": 36}).encode())
for line in sys.stdin:
    message = json.loads(line)
    if message["t"] == "say":
        send(message["kind"], json.dumps(message["message"]).encode())
    elif message["t"] == "picture":
        send(1, struct.pack("<BBHII", 1, 1, 0, 7, 40) + b"p" * message["bytes"])
    elif message["t"] == "die":
        os._exit(3)
    else:
        note(**message)
note(t="end")
if "deaf" in sys.argv:
    signal.pause()
