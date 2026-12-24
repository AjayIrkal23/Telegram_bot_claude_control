"""The bytes that leave the child (contracts 14.1, 14.3, 14.4) and what has to be read out of an encoded picture."""
import collections
import json
import os
import struct
import threading

APP, VIDEO, AUDIO, AGENT = 0, 1, 2, 3           # types of the child's output
HEADER = struct.Struct("<BBHII")                # kind, flags, 0, seq, ms
PART = struct.Struct("<IHH")                    # message, part, parts
PART_SIZE = 16 * 1024                           # of one message of a data channel, with its head
SOUND_WAITING = 10                              # packets of 20 ms; older ones are worth nothing


def media(kind: int, key: bool, seq: int, ms: int, data: bytes) -> bytes:
    return HEADER.pack(kind, 1 if key else 0, 0, seq & 0xFFFFFFFF, ms & 0xFFFFFFFF) + data


def parts(number: int, message: bytes) -> list[bytes]:
    """A message cut for the data channel `video`."""
    room = PART_SIZE - PART.size
    pieces = [message[at:at + room] for at in range(0, len(message), room)] or [b""]
    return [PART.pack(number & 0xFFFFFFFF, place, len(pieces)) + piece for place, piece in enumerate(pieces)]


def units(data: bytes):
    """(type, start) of every NAL unit of an Annex B access unit. Only the head is of interest, so the search ends with
    the first slice: a picture of 100 KB is not read to its end thirty times a second."""
    at = data.find(b"\x00\x00\x01")
    while 0 <= at < len(data) - 3:
        kind = data[at + 3] & 0x1F
        yield kind, at + 3
        if kind in (1, 5):
            return
        at = data.find(b"\x00\x00\x01", at + 3)


def h264_key(data: bytes) -> bool:
    """x264 marks plain I pictures as key frames too; a decoder can only start at NAL type 5."""
    return any(kind == 5 for kind, _ in units(data))


def h264_codec(data: bytes) -> str | None:
    """`avc1.42C028` out of the sequence header, None without one."""
    for kind, at in units(data):
        if kind == 7 and len(data) >= at + 4:
            return "avc1." + data[at + 1:at + 4].hex().upper()
    return None


def encoded(data: bytes) -> tuple:
    """(key frame, codec, data) of what an encoder made; the codec only where a decoder can start."""
    if data[:2] == b"\xff\xd8":
        return True, "jpeg", data
    if data[:3] == b"\0\0\1" or data[:4] == b"\0\0\0\1":
        key = h264_key(data)
        return key, h264_codec(data) if key else None, data
    key = bool(data) and not data[0] & 1
    return key, "vp8" if key else None, data


class Out:
    """Standard output with a thread of its own, so that a slow agent never holds up the keys. Pictures cannot pile up,
    because only as many are made as the viewer acknowledges; sound that waits too long is thrown away."""

    def __init__(self, fd: int, ended):
        self._fd, self._ended = fd, ended
        self._items: collections.deque = collections.deque()
        self._wake = threading.Condition()
        self._stop = False
        self._thread = threading.Thread(target=self._run, daemon=True)
        self._thread.start()

    def say(self, message: dict, kind: int = APP) -> None:
        self.put(kind, json.dumps(message, separators=(",", ":")).encode())

    def put(self, kind: int, payload: bytes) -> None:
        with self._wake:
            if kind == AUDIO:
                waiting = [one for one in self._items if one[0] == AUDIO]
                if len(waiting) >= SOUND_WAITING:
                    self._items.remove(waiting[0])
            self._items.append((kind, payload))
            self._wake.notify()

    def close(self, seconds: float) -> None:
        """What is still waiting goes out, if somebody takes it."""
        with self._wake:
            self._stop = True
            self._wake.notify()
        self._thread.join(seconds)

    def _run(self) -> None:
        try:
            while True:
                with self._wake:
                    while not self._items:
                        if self._stop:
                            return
                        self._wake.wait()
                    kind, payload = self._items.popleft()
                rest = memoryview(struct.pack(">IB", len(payload), kind) + payload)
                while rest:
                    rest = rest[os.write(self._fd, rest):]
        except OSError:                         # the agent is gone
            self._ended()
