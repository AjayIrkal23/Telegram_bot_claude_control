"""The fake child of the screen (contracts 14.1, 14.4): sends one grey picture again and again, ten times a second, and
writes everything that it gets to $VPC_FAKE_SCREEN. A stand-in for vpc/screen/main.py in `screen_cmd`."""
import base64
import json
import os
import struct
import sys
import threading
import time

FRAMES = {                                      # 64×36 grey, each a whole picture
    "jpeg": "/9j/4AAQSkZJRgABAgAAAQABAAD//gAQTGF2YzYyLjExLjEwMAD/2wBDAAgoKC8oLzc3Nzc3N0E8QUNDQ0FBQUFDQ0NISEhVVVVISEhD"
            "Q0hIUFBVVVxfXFdXVVdfX2RkZHh4c3OMjJGsrM//xABKAAEAAAAAAAAAAAAAAAAAAAAAAQEAAAAAAAAAAAAAAAAAAAAAEAEAAAAAAAAAAAAAAAAA"
            "AAAAEQEAAAAAAAAAAAAAAAAAAAAA/8AAEQgAJABAAwEiAAIRAAMRAP/aAAwDAQACEQMRAD8AAAAAAAAAAAAAAAAAAAAAAAAA/9k=",
    "vp8": "sAIAnQEqQAAkAABHCIWFiIWEiAICAAaOYhNnmY8vAP5oAA=="}

out, turn, running = sys.stdout.buffer, threading.Lock(), threading.Event()


def send(kind: int, payload: bytes) -> None:
    with turn:
        out.write(struct.pack(">IB", len(payload), kind) + payload)
        out.flush()


def say(kind: int, **message) -> None:
    """kind 0: to the app, 3: to the agent."""
    send(kind, json.dumps(message).encode())


def note(message: dict) -> None:
    with open(os.environ["VPC_FAKE_SCREEN"], "a") as file:
        file.write(json.dumps(message) + "\n")


def frames(picture: bytes) -> None:
    number, began = 0, time.monotonic()
    while True:
        running.wait()
        number += 1
        send(1, struct.pack("<BBHII", 1, 1, 0, number, int((time.monotonic() - began) * 1000)) + picture)
        time.sleep(0.1)


def main() -> None:
    config = json.loads(sys.stdin.readline())
    note({"t": "config", **config})
    codec = next((one for one in config.get("codecs") or [] if one in FRAMES), "jpeg")
    say(0, t="video", codec=codec, w=64, h=36, monitor=config.get("monitor"), cursor="client")
    running.set()
    threading.Thread(target=frames, args=(base64.b64decode(FRAMES[codec]),), daemon=True).start()
    for line in sys.stdin:
        message = json.loads(line)
        note(message)
        kind = message.get("t")
        if kind in ("pause", "resume"):
            (running.clear if kind == "pause" else running.set)()
            say(3, t=kind)
        elif kind == "audio":
            say(3, t="audio", on=bool(message.get("on")))
        elif kind in ("take_control", "give_control"):
            say(0, t="control", granted=kind == "take_control", reason=None if kind == "take_control" else "view_only")
    note({"t": "end"})


if __name__ == "__main__":
    main()
