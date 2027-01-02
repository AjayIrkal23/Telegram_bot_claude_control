"""The X11 libraries through ctypes: only what the live screen needs. No package has to be installed for it."""
import ctypes as c
import os

P, UL, I, U = c.c_void_p, c.c_ulong, c.c_int, c.c_uint         # noqa: E741
Ip, Up, ULp = c.POINTER(I), c.POINTER(U), c.POINTER(UL)
GENERIC, MAPPING = 35, 34                       # event types
ZPIXMAP, ALL_PLANES = 2, c.c_ulong(-1).value
RAW_KEY, RAW_BUTTON, RAW_MOTION, ALL_MASTERS = 13, 15, 17, 1
CAPS_LOCK = 2                                   # bit of LockMask


class Event(c.Structure):
    _fields_ = [("pad", c.c_long * 24)]


class Image(c.Structure):
    _fields_ = [("width", I), ("height", I), ("xoffset", I), ("format", I), ("data", P), ("byte_order", I),
                ("bitmap_unit", I), ("bitmap_bit_order", I), ("bitmap_pad", I), ("depth", I), ("bytes_per_line", I),
                ("bits_per_pixel", I), ("red_mask", UL), ("green_mask", UL), ("blue_mask", UL)]


class Shared(c.Structure):
    _fields_ = [("shmseg", UL), ("shmid", I), ("shmaddr", P), ("readOnly", I)]


class Monitor(c.Structure):
    _fields_ = [("name", UL), ("primary", I), ("automatic", I), ("noutput", I), ("x", I), ("y", I), ("width", I),
                ("height", I), ("mwidth", I), ("mheight", I), ("outputs", P)]


class Cursor(c.Structure):
    _fields_ = [("x", c.c_short), ("y", c.c_short), ("width", c.c_ushort), ("height", c.c_ushort),
                ("xhot", c.c_ushort), ("yhot", c.c_ushort), ("serial", UL), ("pixels", ULp), ("atom", UL),
                ("name", c.c_char_p)]


class Cookie(c.Structure):
    _fields_ = [("type", I), ("serial", UL), ("send_event", I), ("display", P), ("extension", I), ("evtype", I),
                ("cookie", U), ("data", P)]


class Raw(c.Structure):
    _fields_ = [("type", I), ("serial", UL), ("send_event", I), ("display", P), ("extension", I), ("evtype", I),
                ("time", UL), ("deviceid", I), ("sourceid", I), ("detail", I), ("flags", I)]


class Mask(c.Structure):
    _fields_ = [("deviceid", I), ("mask_len", I), ("mask", c.POINTER(c.c_ubyte))]


class Device(c.Structure):
    _fields_ = [("deviceid", I), ("name", c.c_char_p), ("use", I), ("attachment", I), ("enabled", I),
                ("num_classes", I), ("classes", P)]


class KeyState(c.Structure):
    _fields_ = [("group", c.c_ubyte), ("locked_group", c.c_ubyte), ("base_group", c.c_ushort),
                ("latched_group", c.c_ushort), ("mods", c.c_ubyte), ("base_mods", c.c_ubyte),
                ("latched_mods", c.c_ubyte), ("locked_mods", c.c_ubyte), ("compat_state", c.c_ubyte),
                ("grab_mods", c.c_ubyte), ("compat_grab_mods", c.c_ubyte), ("lookup_mods", c.c_ubyte),
                ("compat_lookup_mods", c.c_ubyte), ("ptr_buttons", c.c_ushort)]


ON_ERROR = c.CFUNCTYPE(I, P, P)
ON_END = c.CFUNCTYPE(I, P)


def _library(name: str, functions: dict):
    lib = c.CDLL(name)
    for function, (result, *args) in functions.items():
        known = getattr(lib, function)
        known.restype, known.argtypes = result, args
    return lib


X = _library("libX11.so.6", {
    "XInitThreads": (I,), "XOpenDisplay": (P, c.c_char_p), "XCloseDisplay": (I, P), "XDefaultRootWindow": (UL, P),
    "XDefaultScreen": (I, P), "XDefaultDepth": (I, P, I), "XDefaultVisual": (P, P, I), "XSync": (I, P, I),
    "XFlush": (I, P), "XPending": (I, P), "XNextEvent": (I, P, P), "XConnectionNumber": (I, P), "XFree": (I, P),
    "XGetEventData": (I, P, P), "XFreeEventData": (None, P, P), "XGetAtomName": (P, P, UL),
    "XQueryPointer": (I, P, UL, ULp, ULp, Ip, Ip, Ip, Ip, Up), "XQueryKeymap": (I, P, c.c_char * 32),
    "XKeysymToKeycode": (c.c_ubyte, P, UL), "XkbKeycodeToKeysym": (UL, P, c.c_ubyte, I, I),
    "XkbGetState": (I, P, U, c.POINTER(KeyState)), "XDisplayKeycodes": (I, P, Ip, Ip),
    "XGetKeyboardMapping": (ULp, P, c.c_ubyte, I, Ip), "XChangeKeyboardMapping": (I, P, I, I, ULp, I),
    "XRefreshKeyboardMapping": (I, P), "XSetErrorHandler": (P, P), "XSetIOErrorHandler": (P, P),
    "XQueryExtension": (I, P, c.c_char_p, Ip, Ip, Ip)})
TEST = _library("libXtst.so.6", {
    "XTestFakeMotionEvent": (I, P, I, I, I, UL), "XTestFakeButtonEvent": (I, P, U, I, UL),
    "XTestFakeKeyEvent": (I, P, U, I, UL), "XTestQueryExtension": (I, P, Ip, Ip, Ip, Ip)})
EXT = _library("libXext.so.6", {
    "XShmQueryExtension": (I, P), "XShmCreateImage": (c.POINTER(Image), P, P, U, I, P, c.POINTER(Shared), U, U),
    "XShmAttach": (I, P, c.POINTER(Shared)), "XShmDetach": (I, P, c.POINTER(Shared)),
    "XShmGetImage": (I, P, UL, c.POINTER(Image), I, I, UL)})
FIXES = _library("libXfixes.so.3", {
    "XFixesGetCursorImage": (c.POINTER(Cursor), P), "XFixesQueryExtension": (I, P, Ip, Ip),
    "XFixesSelectCursorInput": (None, P, UL, UL)})
RANDR = _library("libXrandr.so.2", {
    "XRRGetMonitors": (c.POINTER(Monitor), P, UL, I, Ip), "XRRFreeMonitors": (None, c.POINTER(Monitor)),
    "XRRSelectInput": (None, P, UL, I), "XRRQueryExtension": (I, P, Ip, Ip),
    "XRRUpdateConfiguration": (I, P)})
INPUT = _library("libXi.so.6", {
    "XIQueryVersion": (I, P, Ip, Ip), "XISelectEvents": (I, P, UL, c.POINTER(Mask), I),
    "XIQueryDevice": (c.POINTER(Device), P, I, Ip), "XIFreeDeviceInfo": (None, c.POINTER(Device))})

_on_error = ON_ERROR(lambda *_: 0)
_on_end = None                                  # kept here, or Python would throw the callback away


def calm(ended=None) -> None:
    """An error of one request (a monitor changed its size at the wrong moment) must not end the process, which is what
    Xlib does by itself. GTK sets handlers of its own, so this is called again after it has started.
    ended(): the X server is gone; the process has to end in there. Left out: as said before."""
    global _on_end
    X.XSetErrorHandler(c.cast(_on_error, P))
    if ended:
        _on_end = ON_END(lambda *_: (ended(), os._exit(0)))
    if _on_end:
        X.XSetIOErrorHandler(c.cast(_on_end, P))


def connect() -> int:
    display = X.XOpenDisplay(None)
    if not display:
        raise ConnectionError("no X server")
    return display


def monitors(display) -> list[dict]:
    """The same names and places as `xrandr --listmonitors`."""
    count = I()
    found = RANDR.XRRGetMonitors(display, X.XDefaultRootWindow(display), 1, c.byref(count))
    rows = []
    for one in found[:count.value] if count.value > 0 else ():
        name = X.XGetAtomName(display, one.name)
        rows.append({"id": c.string_at(name).decode("utf-8", "replace"), "x": one.x, "y": one.y, "w": one.width,
                     "h": one.height, "primary": bool(one.primary)})
        X.XFree(name)
    if found:
        RANDR.XRRFreeMonitors(found)
    return rows


def pointer(display) -> tuple[int, int]:
    root, child, x, y, wx, wy, mask = UL(), UL(), I(), I(), I(), I(), U()
    X.XQueryPointer(display, X.XDefaultRootWindow(display), c.byref(root), c.byref(child), c.byref(x), c.byref(y),
                    c.byref(wx), c.byref(wy), c.byref(mask))
    return x.value, y.value


def symbols(display) -> dict[int, list[int]]:
    """What each key gives now, with Shift and without; nothing but zeros for a key that nobody uses."""
    first, last, each = I(), I(), I()
    X.XDisplayKeycodes(display, c.byref(first), c.byref(last))
    count = last.value - first.value + 1
    table = X.XGetKeyboardMapping(display, first.value, count, c.byref(each))
    found = {first.value + key: table[key * each.value:(key + 1) * each.value] for key in range(count)}
    X.XFree(table)
    return found


def learn(display, code: int, symbol: int) -> None:
    """From now on this key gives this letter, 0 for none."""
    X.XChangeKeyboardMapping(display, code, 2, (UL * 2)(symbol, symbol), 1)
    X.XSync(display, 0)


def events(display):
    """Every event that waits, one after the other. The same memory is used for all of them."""
    event = Event()
    while X.XPending(display):
        X.XNextEvent(display, c.byref(event))
        yield event, c.cast(c.byref(event), Ip).contents.value


def extension(display, name: bytes) -> tuple[int, int]:
    """(opcode, number of its first event)"""
    opcode, first, error = I(), I(), I()
    X.XQueryExtension(display, name, c.byref(opcode), c.byref(first), c.byref(error))
    return opcode.value, first.value
