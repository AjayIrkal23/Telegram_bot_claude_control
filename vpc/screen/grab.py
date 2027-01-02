"""The picture of one monitor of an X server, taken in a thread through shared memory.

GStreamer's ximagesrc would take thirty pictures a second for ever, encode them all and end the process when the monitor
changes its size. Here a picture that is the same as the last one goes nowhere, so a still screen costs no encoding and
no traffic, and after a key or a click the thread looks at once instead of waiting for its turn."""
import ctypes as c
import threading
import time

from .encode import Gst, Raw
from .loop import soon
from .xlib import ALL_PLANES, EXT, ZPIXMAP, Shared, X, connect

HURRY, HURRY_FOR = 1 / 120, 0.15                # seconds between two looks after an input, and how long
STILL, REST = 5.0, 0.1                          # nothing has changed for so long: look only every tenth of a second
FAILS = 3                                       # pictures that fail one after the other: the monitor is another one

libc = c.CDLL(None, use_errno=True)
libc.shmget.argtypes = [c.c_int, c.c_size_t, c.c_int]
libc.shmat.restype, libc.shmat.argtypes = c.c_void_p, [c.c_int, c.c_void_p, c.c_int]
libc.shmdt.argtypes, libc.shmctl.argtypes = [c.c_void_p], [c.c_int, c.c_int, c.c_void_p]
libc.memcmp.argtypes = [c.c_void_p, c.c_void_p, c.c_size_t]
NEW, REMOVE = 0o1000 | 0o600, 0                 # IPC_CREAT for us alone, IPC_RMID


class _Memory:
    """An image that the X server writes into."""

    def __init__(self, display, size):
        screen = X.XDefaultScreen(display)
        self._display, self._shared = display, Shared()
        self.image = EXT.XShmCreateImage(display, X.XDefaultVisual(display, screen), X.XDefaultDepth(display, screen),
                                         ZPIXMAP, None, c.byref(self._shared), *size)
        if not self.image or self.image.contents.bits_per_pixel != 32 or self.image.contents.red_mask != 0xFF0000:
            raise OSError("this X server has other colours than 8 bits each")
        self.length = self.image.contents.bytes_per_line * size[1]
        number = libc.shmget(0, self.length, NEW)
        self.at = libc.shmat(number, None, 0) if number >= 0 else None
        if self.at in (None, c.c_void_p(-1).value):
            if number >= 0:
                libc.shmctl(number, REMOVE, None)       # else it lives until the PC is started again
            raise OSError("no shared memory")
        self._shared.shmid = number
        self._shared.shmaddr = self.image.contents.data = self.at
        EXT.XShmAttach(display, c.byref(self._shared))
        X.XSync(display, 0)
        libc.shmctl(number, REMOVE, None)       # it goes away with the last one who uses it, also after a crash

    def close(self):
        EXT.XShmDetach(self._display, c.byref(self._shared))
        X.XSync(self._display, 0)
        libc.shmdt(self.at)
        self.image.contents.data = None
        X.XFree(self.image)


class Grabber(threading.Thread):
    def __init__(self, place: dict, fps: int, picture, failed):
        """picture(raw) and failed(why) come on the main loop."""
        super().__init__(daemon=True)
        self._at, self._size = (place["x"], place["y"]), (place["w"], place["h"])
        self._turn, self._picture, self._failed = 1 / fps, picture, failed
        self._wake = threading.Event()
        self._hurry_until = 0.0
        self._newest: Raw | None = None
        self._ended = False

    def hurry(self) -> None:
        """Something was put in: its effect comes in a moment."""
        self._hurry_until = time.monotonic() + HURRY_FOR
        self._wake.set()

    def end(self) -> None:
        self._ended = True
        self._wake.set()
        self.join(2)

    def run(self) -> None:
        display = None
        try:
            display = connect()
            if not EXT.XShmQueryExtension(display):
                raise OSError("this X server shares no memory")
            pair = [_Memory(display, self._size) for _ in range(2)]
            try:
                self._look(display, *pair)
            finally:
                for one in pair:
                    one.close()
        except Exception as error:                  # a thread that just dies would leave the picture standing
            soon(self._over, str(error))
        finally:
            if display:
                X.XCloseDisplay(display)

    def _look(self, display, now: _Memory, last: _Memory) -> None:
        root, fails, changed, first = X.XDefaultRootWindow(display), 0, time.monotonic(), True
        while not self._ended:
            began = time.monotonic()
            if not EXT.XShmGetImage(display, root, now.image, *self._at, ALL_PLANES):
                fails += 1
                if fails >= FAILS:
                    raise OSError("the monitor has changed")
            else:
                fails = 0
                if first or libc.memcmp(now.at, last.at, now.length):
                    changed, first = began, False
                    self._show(Raw(Gst.Buffer.new_wrapped(c.string_at(now.at, now.length)), self._size))
                    now, last = last, now
            quiet = self._turn if began - changed < STILL else max(REST, self._turn)
            turn = min(HURRY, self._turn) if began < self._hurry_until else quiet
            self._wake.wait(max(0.0, began + turn - time.monotonic()))
            self._wake.clear()

    def _show(self, raw: Raw) -> None:
        """Only the newest one waits for the main loop: each has eight million bytes."""
        waits, self._newest = self._newest is not None, raw
        if not waits:
            soon(self._take)

    def _take(self) -> None:
        raw, self._newest = self._newest, None
        if raw and not self._ended:
            self._picture(raw)

    def _over(self, why: str) -> None:
        if not self._ended:
            self._failed(why)
