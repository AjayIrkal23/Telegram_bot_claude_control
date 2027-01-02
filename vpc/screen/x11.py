"""A monitor of an X server, seen and controlled (ui-screen.md 5). The same shape as mutter.py. The pointer is not in
the picture: its shape and place go to the app, which draws it without any delay."""
import base64
import ctypes as c
import struct
import zlib

from .desktop import SETTLE, Gone
from .grab import Grabber
from .loop import every, later, readable
from .x11_input import Hands
from .xlib import FIXES, MAPPING, RANDR, X, calm, connect, events, extension, monitors

LOOK = 0.033                                    # seconds between two looks at the pointer
LARGEST = 128                                   # pixels of a pointer that a browser takes


def png(width: int, height: int, pixels: list[int]) -> bytes:
    """pixels: ARGB with the colours already multiplied by the alpha, as X keeps them."""
    rows = bytearray()
    for y in range(height):
        rows.append(0)
        for pixel in pixels[y * width:(y + 1) * width]:
            alpha = pixel >> 24 & 255
            rows += bytes(min(255, (pixel >> shift & 255) * 255 // alpha) if alpha else 0 for shift in (16, 8, 0))
            rows.append(alpha)

    def part(name: bytes, data: bytes) -> bytes:
        return struct.pack(">I", len(data)) + name + data + struct.pack(">I", zlib.crc32(name + data))
    return (b"\x89PNG\r\n\x1a\n" + part(b"IHDR", struct.pack(">IIBBBBB", width, height, 8, 6, 0, 0, 0))
            + part(b"IDAT", zlib.compress(bytes(rows))) + part(b"IEND", b""))


class Screen:
    cursor = "client"

    def __init__(self, desktop, monitor: str, fps: int, picture, changed, ended, say, keeper, last_word, put):
        """last_word(): the X server is gone, and with it this process as soon as it returns; put(): see Hands."""
        self._desktop, self.monitor, self.fps = desktop, monitor, fps
        self._picture, self._changed, self._ended, self._say = picture, changed, ended, say
        calm(last_word)
        self._display = connect()
        self._grabber: Grabber | None = None
        self._place: dict | None = None
        self._shape = None                      # serial of the pointer that the app knows
        self.hands = Hands(self._display, keeper, self._hurry, put)
        root = X.XDefaultRootWindow(self._display)
        _, self._cursor_event = extension(self._display, b"XFIXES")
        _, self._randr_event = extension(self._display, b"RANDR")
        FIXES.XFixesSelectCursorInput(self._display, root, 1)
        RANDR.XRRSelectInput(self._display, root, 1)
        X.XSync(self._display, 0)
        readable(X.XConnectionNumber(self._display), self._heard)
        every(LOOK, self._look)
        desktop.on_lock(lambda on: on and self._grabber and ended("locked"))

    def start(self) -> None:
        """Raises Gone."""
        if self._desktop.locked():
            raise Gone("locked")
        self._place = self._where()
        if self._place is None:
            raise Gone("monitor_gone")
        self.hands.place(self._place)
        mine = self._grabber = Grabber(self._place, self.fps, self._picture,
                                       lambda _why: mine is self._grabber and self._look_again())
        mine.start()
        self.tell_again()

    def stop(self) -> None:
        grabber, self._grabber = self._grabber, None
        self.hands.place(None)
        if grabber:
            grabber.end()

    def tell_again(self) -> None:
        """Shape and place of the pointer."""
        self._shape = self.hands.known = None
        self._point()

    def _hurry(self) -> None:
        if self._grabber:
            self._grabber.hurry()

    # ---- the layout

    def _where(self) -> dict | None:
        return next((row for row in monitors(self._display) if row["id"] == self.monitor), None)

    def _look_again(self) -> None:
        mine = self._grabber
        later(SETTLE, lambda: self._judge(mine))

    def _judge(self, mine: Grabber | None) -> None:
        if mine is None or mine is not self._grabber:
            return
        place = self._where()
        if place is None:
            self._ended("monitor_gone")
        elif place != self._place or not mine.is_alive():
            self._changed()

    # ---- the pointer

    def _heard(self) -> None:
        for event, kind in events(self._display):
            if kind == self._cursor_event + 1:
                self._point()
            elif kind in (self._randr_event, self._randr_event + 1):
                RANDR.XRRUpdateConfiguration(c.byref(event))
                self._look_again()
            elif kind == MAPPING:
                X.XRefreshKeyboardMapping(c.byref(event))

    def _point(self) -> None:
        if self._grabber is None:
            return
        found = FIXES.XFixesGetCursorImage(self._display)
        if not found:
            return
        one = found.contents
        wide, high = one.width, one.height
        if one.serial != self._shape and 0 < wide <= LARGEST and 0 < high <= LARGEST:
            self._shape = one.serial
            picture = png(wide, high, [pixel & 0xFFFFFFFF for pixel in one.pixels[:wide * high]])
            self._say({"t": "cursor", "png": base64.urlsafe_b64encode(picture).rstrip(b"=").decode(), "hx": one.xhot,
                       "hy": one.yhot})
        X.XFree(found)

    def _look(self) -> None:
        self._heard()                           # Xlib may have read events while it waited for an answer
        if self._grabber and (now := self.hands.moved()):
            x, y = now[0] - self._place["x"], now[1] - self._place["y"]
            if 0 <= x < self._place["w"] and 0 <= y < self._place["h"]:
                self._say({"t": "pointer", "x": x / max(1, self._place["w"] - 1),
                           "y": y / max(1, self._place["h"] - 1)})
