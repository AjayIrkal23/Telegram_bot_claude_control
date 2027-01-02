"""A sound program of the test's own, with the frames of contracts 14.6: [u32 big endian length][u8 type][payload].
It writes what it hears into $TALK_LOG, one line of JSON each. As the real one it asks for a tone first and calls the
line open when the agent has answered. What the app sends tells it what to do: `say` {kind, message}, `flood` {n, size}
(voice, with a text after every 100th), `room_end` (End at the PC), `at_end` {says: [[kind, message]]} (what it says
while it is being ended, as after a button pressed at that moment), `deaf` (only SIGKILL ends it), `end`, `die`."""
import json
import os
import signal
import struct
import sys
import time

if "--parts" in sys.argv:
    print(os.environ.get("TALK_PARTS", "yes"))
    sys.exit()

at_end = []


def note(**what):
    with open(os.environ["TALK_LOG"], "a") as file:
        file.write(json.dumps(what) + "\n")


def send(kind, data):
    data = data if isinstance(data, bytes) else json.dumps(data).encode()
    os.write(1, struct.pack(">IB", len(data), kind) + data)


def read():
    head = sys.stdin.buffer.read(5)
    if len(head) < 5:
        note(k="end")
        sys.exit()
    size, kind = struct.unpack(">IB", head)
    return kind, sys.stdin.buffer.read(size)


def ended(*_):
    for kind, message in at_end:
        send(kind, message)
    note(k="SIGTERM")
    os._exit(0)


signal.signal(signal.SIGTERM, ended)
kind, data = read()
config = json.loads(data)
note(k="config", kind=kind, pid=os.getpid(), display=os.environ.get("DISPLAY"), config=config)
send(3, {"t": "tone"})
while True:
    kind, data = read()
    if kind == 2:
        note(k=2, bytes=len(data), head=data[:4].hex())
        continue
    said = json.loads(data)
    note(k=kind, **said)
    if kind == 3 and said["t"] == "tone":
        send(0, {"t": "state", "phase": "open", "room": "muted" if config["muted"] else "on", "weak": False,
                 "since": int(time.time())})
    elif kind != 0:
        continue
    elif said["t"] == "say":
        send(said["kind"], said["message"])
    elif said["t"] == "flood":
        for number in range(said["n"]):
            send(2, b"v" * said["size"])
            if number % 100 == 0:
                send(0, {"t": "heard", "seq": number})
        send(0, {"t": "flooded"})
    elif said["t"] == "at_end":
        at_end = said["says"]
    elif said["t"] == "deaf":
        signal.signal(signal.SIGTERM, signal.SIG_IGN)
    elif said["t"] == "room_end":
        send(3, {"t": "muted", "on": True})
        send(0, {"t": "closed", "reason": "ended_here"})
        sys.exit()
    elif said["t"] == "end":
        send(0, {"t": "closed", "reason": "ended"})
        sys.exit()
    elif said["t"] == "die":
        os._exit(3)
