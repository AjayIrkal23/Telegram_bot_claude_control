"""Whether somebody sits at a PC that others use too (ui-screen.md 5). Nobody is watched, only that something moved.

Our own input would look the same, and so would that of a second viewer (his phone beside his computer). So every child
writes down when it has put something in, where all of them see it."""
import ctypes as c
import mmap
import os
import struct
import time

from .loop import every, readable

OURS = 1.0                                      # seconds after an input of ours in which one may still come from it
HERE = 10                                       # seconds without a movement until nobody types any more


class Stamp:
    """The time of the last input of all our children on this PC."""

    def __init__(self, folder: str | None):
        self._mine, self._shared = 0.0, None
        try:
            os.makedirs(f"{folder}/vpc", mode=0o700, exist_ok=True)
            file = os.open(f"{folder}/vpc/screen-input", os.O_RDWR | os.O_CREAT | os.O_NOFOLLOW, 0o600)
            os.ftruncate(file, 8)
            self._shared = mmap.mmap(file, 8)
            os.close(file)
        except OSError:                         # then only our own input is known
            pass

    def put(self) -> None:
        self._mine = time.monotonic()
        if self._shared:
            struct.pack_into("<d", self._shared, 0, self._mine)

    def ago(self) -> float:
        shared = struct.unpack_from("<d", self._shared, 0)[0] if self._shared else 0.0
        now = time.monotonic()
        return now - max([self._mine] + [shared] * (shared <= now))     # a time before the last restart does not count


class People:
    """seen() for every movement at the desk; say(message) with `presence` when it starts and stops."""

    def __init__(self, desktop, stamp: Stamp, x11: bool, seen, say):
        self._desktop, self._stamp, self._seen, self._say = desktop, stamp, seen, say
        idle = desktop.idle()                   # before our first input it is that of the people
        self._last = time.monotonic() - idle if idle is not None else None
        self._told: bool | None = None
        self._tests: set[int] = set()
        if x11:
            self._listen()
        else:
            every(1, self._ask)
        every(1, self._tell)
        self._tell()

    def _somebody(self, ago: float = 0.0) -> None:
        self._last = time.monotonic() - ago
        self._seen()
        self._tell()

    def _tell(self) -> None:
        idle = time.monotonic() - self._last if self._last is not None else None
        here = idle is not None and idle < HERE
        if here != self._told:
            self._told = here
            self._say({"t": "presence", "local_input": here, "idle_s": None if idle is None else int(idle),
                       "locked": False})

    # ---- Wayland: only the time since the last input is known

    def _ask(self) -> None:
        idle = self._desktop.idle()
        if idle is not None and idle < 1.5 and idle < self._stamp.ago() - OURS:
            self._somebody(idle)

    # ---- X11: every movement names the device it comes from

    def _listen(self) -> None:
        from . import xlib as x
        self._x, self._display = x, x.connect()
        self._opcode, _ = x.extension(self._display, b"XInputExtension")
        major, minor = x.I(2), x.I(2)
        x.INPUT.XIQueryVersion(self._display, c.byref(major), c.byref(minor))
        self._devices()
        bits = (c.c_ubyte * 4)()
        for event in (x.RAW_KEY, x.RAW_BUTTON, x.RAW_MOTION):
            bits[event >> 3] |= 1 << (event & 7)
        mask = x.Mask(x.ALL_MASTERS, 4, bits)
        x.INPUT.XISelectEvents(self._display, x.X.XDefaultRootWindow(self._display), c.byref(mask), 1)
        x.X.XSync(self._display, 0)
        readable(x.X.XConnectionNumber(self._display), self._heard)

    def _devices(self) -> None:
        count = self._x.I()
        found = self._x.INPUT.XIQueryDevice(self._display, 0, c.byref(count))
        self._tests = {one.deviceid for one in found[:count.value] if b"XTEST" in (one.name or b"")}
        self._x.INPUT.XIFreeDeviceInfo(found)

    def _heard(self) -> None:
        x, somebody = self._x, False
        for event, kind in x.events(self._display):
            cookie = c.cast(c.byref(event), c.POINTER(x.Cookie))
            if kind == x.GENERIC and cookie.contents.extension == self._opcode and \
                    x.X.XGetEventData(self._display, cookie):
                source = c.cast(cookie.contents.data, c.POINTER(x.Raw)).contents.sourceid
                x.X.XFreeEventData(self._display, cookie)
                # Another remote tool also comes in through the test extension. When we put nothing in, it is one.
                somebody |= source not in self._tests or self._stamp.ago() > OURS
        if somebody:
            self._somebody()
