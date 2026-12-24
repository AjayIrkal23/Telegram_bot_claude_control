# Input, cursor and clipboard mechanics on a PRIVATE Xvfb. Refuses to run against any other server.
import ctypes as C, os, subprocess, sys, time

assert os.environ.get("DISPLAY") == ":94", "only the private Xvfb"
assert open("/tmp/.X94-lock").read().split()[0] == os.environ["XVFB_PID"], "not our Xvfb"

X = C.CDLL("libX11.so.6"); T = C.CDLL("libXtst.so.6"); XI = C.CDLL("libXi.so.6")
XF = C.CDLL("libXfixes.so.3"); SS = C.CDLL("libXss.so.1")
P, UL, I, U = C.c_void_p, C.c_ulong, C.c_int, C.c_uint
for f, res, args in [
    (X.XOpenDisplay, P, [C.c_char_p]), (X.XDefaultRootWindow, UL, [P]), (X.XSync, I, [P, I]), (X.XCloseDisplay, I, [P]),
    (X.XQueryPointer, I, [P, UL] + [C.POINTER(UL)] * 2 + [C.POINTER(I)] * 4 + [C.POINTER(U)]),
    (X.XQueryKeymap, I, [P, C.c_char * 32]), (X.XKeysymToKeycode, C.c_ubyte, [P, UL]),
    (X.XkbKeycodeToKeysym, UL, [P, C.c_ubyte, I, I]), (X.XPending, I, [P]), (X.XNextEvent, I, [P, P]),
    (X.XGetEventData, I, [P, P]), (X.XFreeEventData, None, [P, P]), (X.XFree, I, [P]),
    (X.XDisplayKeycodes, I, [P, C.POINTER(I), C.POINTER(I)]),
    (X.XGetKeyboardMapping, C.POINTER(UL), [P, C.c_ubyte, I, C.POINTER(I)]),
    (X.XChangeKeyboardMapping, I, [P, I, I, C.POINTER(UL), I]),
    (T.XTestFakeMotionEvent, I, [P, I, I, I, UL]), (T.XTestFakeButtonEvent, I, [P, U, I, UL]),
    (T.XTestFakeKeyEvent, I, [P, U, I, UL]),
    (SS.XScreenSaverAllocInfo, P, []), (SS.XScreenSaverQueryInfo, I, [P, UL, P])]:
    f.restype, f.argtypes = res, args


def opendisplay():
    d = X.XOpenDisplay(None); assert d; return d


def pointer(d):
    r, c = UL(), UL(); a, b, wx, wy, m = I(), I(), I(), I(), U()
    X.XQueryPointer(d, X.XDefaultRootWindow(d), C.byref(r), C.byref(c), C.byref(a), C.byref(b), C.byref(wx), C.byref(wy), C.byref(m))
    return a.value, b.value


if sys.argv[1:] == ["hold-shift-and-die"]:
    d = opendisplay(); T.XTestFakeKeyEvent(d, X.XKeysymToKeycode(d, 0xFFE1), 1, 0); X.XSync(d, 0)
    os._exit(0)


class Ev(C.Structure):
    _fields_ = [("pad", C.c_long * 24)]


class Cookie(C.Structure):
    _fields_ = [("type", I), ("serial", UL), ("send_event", I), ("display", P), ("extension", I), ("evtype", I), ("cookie", U), ("data", P)]


class Raw(C.Structure):
    _fields_ = [("type", I), ("serial", UL), ("send_event", I), ("display", P), ("extension", I), ("evtype", I), ("time", UL),
                ("deviceid", I), ("sourceid", I), ("detail", I), ("flags", I)]


class Mask(C.Structure):
    _fields_ = [("deviceid", I), ("mask_len", I), ("mask", C.POINTER(C.c_ubyte))]


class DevInfo(C.Structure):
    _fields_ = [("deviceid", I), ("name", C.c_char_p), ("use", I), ("attachment", I), ("enabled", I), ("num_classes", I), ("classes", P)]


class Saver(C.Structure):
    _fields_ = [("window", UL), ("state", I), ("kind", I), ("til_or_since", UL), ("idle", UL), ("eventMask", UL)]


XI.XIQueryVersion.argtypes = [P, C.POINTER(I), C.POINTER(I)]
XI.XISelectEvents.argtypes = [P, UL, C.POINTER(Mask), I]
XI.XIQueryDevice.restype = C.POINTER(DevInfo); XI.XIQueryDevice.argtypes = [P, I, C.POINTER(I)]

d, listen = opendisplay(), opendisplay()
# 1. absolute motion (screen -1 = current screen)
T.XTestFakeMotionEvent(d, -1, 640, 360, 0); X.XSync(d, 0); print("1 motion -> pointer", pointer(d))

# 2. XI2 raw events carry the source device: XTEST events are told apart from real hardware
n = I(); info = XI.XIQueryDevice(d, 0, C.byref(n))
names = {info[i].deviceid: info[i].name.decode() for i in range(n.value)}
ma, mi = I(2), I(2); XI.XIQueryVersion(listen, C.byref(ma), C.byref(mi))
bits = (C.c_ubyte * 4)()
for ev in (13, 15, 17):
    bits[ev >> 3] |= 1 << (ev & 7)
XI.XISelectEvents(listen, X.XDefaultRootWindow(listen), C.byref(Mask(1, 4, bits)), 1); X.XSync(listen, 0)


def saver_idle():
    s = SS.XScreenSaverAllocInfo(); SS.XScreenSaverQueryInfo(d, X.XDefaultRootWindow(d), s)
    v = C.cast(s, C.POINTER(Saver)).contents.idle; X.XFree(s); return v


time.sleep(1.5)
idle_before = saver_idle()
T.XTestFakeMotionEvent(d, -1, 700, 400, 0)
for b in (1, 4, 5):
    T.XTestFakeButtonEvent(d, b, 1, 0); T.XTestFakeButtonEvent(d, b, 0, 0)
kc_a = X.XKeysymToKeycode(d, 0x61)
T.XTestFakeKeyEvent(d, kc_a, 1, 0); T.XTestFakeKeyEvent(d, kc_a, 0, 0); X.XSync(d, 0)
print("3 XScreenSaver idle ms before", idle_before, "after XTest input", saver_idle())
time.sleep(0.3)
seen = {}
e = Ev()
while X.XPending(listen):
    X.XNextEvent(listen, C.byref(e))
    ck = C.cast(C.byref(e), C.POINTER(Cookie)).contents
    if ck.type == 35 and X.XGetEventData(listen, C.byref(ck)):
        r = C.cast(ck.data, C.POINTER(Raw)).contents
        kind = {13: "key", 15: "button", 17: "motion"}[r.evtype]
        seen.setdefault((kind, r.sourceid, names.get(r.sourceid)), []).append(r.detail)
        X.XFreeEventData(listen, C.byref(ck))
for k, v in seen.items():
    print("2 raw", k, "details", v)
print("2 devices", names, "evdev KEY_A=30 -> X keycode", kc_a)

# 4. keys pressed by XTest stay down after the injecting client is gone
subprocess.run([sys.executable, __file__, "hold-shift-and-die"], check=True); time.sleep(0.3)
km = (C.c_char * 32)(); X.XQueryKeymap(d, km); shift = X.XKeysymToKeycode(d, 0xFFE1)
print("4 shift still down after the injector died:", bool(km[shift // 8][0] >> (shift % 8) & 1))
T.XTestFakeKeyEvent(d, shift, 0, 0); X.XSync(d, 0)

# 5. text: keys of the layout directly, everything else through spare keycodes; a real GTK entry reads it back
import gi
gi.require_version("Gtk", "3.0"); gi.require_version("Gdk", "3.0")
from gi.repository import Gdk, GLib, Gtk

lo, hi = I(), I(); X.XDisplayKeycodes(d, C.byref(lo), C.byref(hi)); per = I()
kmap = X.XGetKeyboardMapping(d, lo.value, hi.value - lo.value + 1, C.byref(per))
spare = [lo.value + i for i in range(hi.value - lo.value + 1) if not any(kmap[i * per.value + j] for j in range(per.value))]
print("5 keycodes", lo.value, hi.value, "keysyms per code", per.value, "spare", len(spare), spare[:6])


def keysym(ch):
    cp = ord(ch)
    if ch == "\n":
        return 0xFF0D
    return cp if 0x20 <= cp <= 0x7E or 0xA0 <= cp <= 0xFF else 0x01000000 + cp


def tap(kc, shift_down):
    if shift_down:
        T.XTestFakeKeyEvent(d, shift, 1, 0)
    T.XTestFakeKeyEvent(d, kc, 1, 0); T.XTestFakeKeyEvent(d, kc, 0, 0)
    if shift_down:
        T.XTestFakeKeyEvent(d, shift, 0, 0)


def type_text(text, settle, pool, reuse_wait=0.0):
    cache, order = {}, []  # keysym -> spare keycode, least recently used first
    for ch in text:
        ks = keysym(ch); kc = X.XKeysymToKeycode(d, ks)
        level = next((lv for lv in (0, 1) if kc and X.XkbKeycodeToKeysym(d, kc, 0, lv) == ks), None)
        if level is None or kc in pool:
            if ks not in cache:
                if len(cache) < len(pool):
                    kc = pool[len(cache)]
                else:
                    old = order.pop(0); kc = cache.pop(old); time.sleep(reuse_wait)
                arr = (UL * 2)(ks, ks); X.XChangeKeyboardMapping(d, kc, 2, arr, 1); X.XSync(d, 0)
                time.sleep(settle); cache[ks] = kc
            else:
                order.remove(ks)
            order.append(ks)
            kc, level = cache[ks], 0
        tap(kc, level == 1); X.XSync(d, 0)
    return cache


win = Gtk.Window(); entry = Gtk.Entry(); win.add(entry); win.set_default_size(800, 100); win.move(0, 0); win.show_all()


def pump(sec):
    end = time.time() + sec
    while time.time() < end:
        while Gtk.events_pending():
            Gtk.main_iteration_do(False)
        time.sleep(0.005)


pump(0.5)
T.XTestFakeMotionEvent(d, -1, 400, 50, 0); T.XTestFakeButtonEvent(d, 1, 1, 0); T.XTestFakeButtonEvent(d, 1, 0, 0); X.XSync(d, 0); pump(0.3)
want = "Hi! @Z é€ñ ಕನ್ನಡ हि 😀 ok"
import threading
many = "".join(chr(c) for c in range(0x0C85, 0x0CB9) if chr(c).isalpha())[:40] + " end"
cases = [("one spare code, no wait", want, 0.0, spare[:1], 0), ("one spare code, 30 ms after remap", want, 0.03, spare[:1], 0),
         ("one spare code, 30 ms + 100 ms before reuse", want, 0.03, spare[:1], 0.1), ("pool of spare codes, 30 ms", want, 0.03, spare, 0),
         ("40 new letters, pool, no reuse wait", many, 0.03, spare, 0), ("40 new letters, pool, 100 ms before reuse", many, 0.03, spare, 0.1),
         ("pool, no wait at all", want, 0.0, spare, 0)]
for label, text, settle, pool, reuse in cases:
    entry.set_text(""); pump(0.2)
    used, t0 = {}, time.time()
    th = threading.Thread(target=lambda: used.update(type_text(text, settle, pool, reuse))); th.start()
    while th.is_alive():
        pump(0.002)
    took = time.time() - t0
    pump(0.6)
    got = entry.get_text()
    print(f"5 {label}: {'OK' if got == text else 'WRONG'} chars={len(text)} got={len(got)} wrong={sum(a != b for a, b in zip(got, text))} took={took:.2f}s")
    for kc in set(pool):
        arr = (UL * 2)(0, 0); X.XChangeKeyboardMapping(d, kc, 2, arr, 1)
    X.XSync(d, 0); pump(0.3)

# 6. cursor picture and its change notice
class Cur(C.Structure):
    _fields_ = [("x", C.c_short), ("y", C.c_short), ("width", C.c_ushort), ("height", C.c_ushort), ("xhot", C.c_ushort),
                ("yhot", C.c_ushort), ("serial", UL), ("pixels", C.POINTER(UL)), ("atom", UL), ("name", C.c_char_p)]


XF.XFixesGetCursorImage.restype = C.POINTER(Cur); XF.XFixesGetCursorImage.argtypes = [P]
XF.XFixesQueryExtension.argtypes = [P, C.POINTER(I), C.POINTER(I)]; XF.XFixesSelectCursorInput.argtypes = [P, UL, UL]
evb, errb = I(), I(); XF.XFixesQueryExtension(listen, C.byref(evb), C.byref(errb))
XF.XFixesSelectCursorInput(listen, X.XDefaultRootWindow(listen), 1); X.XSync(listen, 0)
while X.XPending(listen):
    X.XNextEvent(listen, C.byref(e))
for label, pos in (("over the text entry", (400, 50)), ("over the empty root", (1500, 900))):
    T.XTestFakeMotionEvent(d, -1, pos[0], pos[1], 0); X.XSync(d, 0); pump(0.3)
    cur = XF.XFixesGetCursorImage(d).contents
    argb = [cur.pixels[i] & 0xFFFFFFFF for i in range(cur.width * cur.height)]
    notices = 0
    while X.XPending(listen):
        X.XNextEvent(listen, C.byref(e))
        notices += C.cast(C.byref(e), C.POINTER(I)).contents.value == evb.value + 1
    print(f"6 cursor {label}: pos=({cur.x},{cur.y}) {cur.width}x{cur.height} hot=({cur.xhot},{cur.yhot}) serial={cur.serial} opaque_px={sum(p >> 24 > 0 for p in argb)} change_notices={notices}")

# 7. clipboard between two processes
owner = subprocess.Popen([sys.executable, "-c",
    "import gi;gi.require_version('Gtk','3.0');gi.require_version('Gdk','3.0')\n"
    "from gi.repository import Gtk,Gdk,GLib\n"
    "Gtk.Clipboard.get(Gdk.SELECTION_CLIPBOARD).set_text('from-owner é ಕ', -1)\n"
    "GLib.timeout_add(4000, Gtk.main_quit); Gtk.main()"])
pump(1.0)
reader = "import gi;gi.require_version('Gtk','3.0');gi.require_version('Gdk','3.0')\nfrom gi.repository import Gtk,Gdk\nprint(repr(Gtk.Clipboard.get(Gdk.SELECTION_CLIPBOARD).wait_for_text()))"
print("7 read while owner lives:", subprocess.run([sys.executable, "-c", reader], capture_output=True, text=True, timeout=10).stdout.strip())
owner.wait(timeout=10)
print("7 read after owner exited (no clipboard manager here):", subprocess.run([sys.executable, "-c", reader], capture_output=True, text=True, timeout=10).stdout.strip())
