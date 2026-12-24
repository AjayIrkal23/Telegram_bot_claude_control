# READ ONLY probe of the real display: no XTest fake call, no keymap or selection change.
import ctypes as C, time

X = C.CDLL("libX11.so.6"); T = C.CDLL("libXtst.so.6"); XI = C.CDLL("libXi.so.6")
XF = C.CDLL("libXfixes.so.3"); SS = C.CDLL("libXss.so.1")
P, UL, I, U = C.c_void_p, C.c_ulong, C.c_int, C.c_uint
X.XOpenDisplay.restype = P; X.XDefaultRootWindow.restype = UL; X.XDefaultRootWindow.argtypes = [P]
X.XInternAtom.restype = UL; X.XInternAtom.argtypes = [P, C.c_char_p, I]
X.XGetSelectionOwner.restype = UL; X.XGetSelectionOwner.argtypes = [P, UL]
X.XSync.argtypes = [P, I]; X.XPending.argtypes = [P]; X.XNextEvent.argtypes = [P, P]
X.XGetEventData.argtypes = [P, P]; X.XFreeEventData.argtypes = [P, P]
X.XDisplayKeycodes.argtypes = [P, C.POINTER(I), C.POINTER(I)]
X.XGetKeyboardMapping.restype = C.POINTER(UL); X.XGetKeyboardMapping.argtypes = [P, C.c_ubyte, I, C.POINTER(I)]
d = X.XOpenDisplay(None); root = X.XDefaultRootWindow(d)

a, b, c, e = I(), I(), I(), I()
T.XTestQueryExtension.argtypes = [P] + [C.POINTER(I)] * 4
print("XTEST present:", bool(T.XTestQueryExtension(d, C.byref(a), C.byref(b), C.byref(c), C.byref(e))), f"v{c.value}.{e.value}")


class XkbState(C.Structure):
    _fields_ = [("group", C.c_ubyte), ("locked_group", C.c_ubyte), ("base_group", C.c_ushort), ("latched_group", C.c_ushort),
                ("mods", C.c_ubyte), ("base_mods", C.c_ubyte), ("latched_mods", C.c_ubyte), ("locked_mods", C.c_ubyte),
                ("compat", C.c_ubyte), ("g1", C.c_ubyte), ("g2", C.c_ubyte), ("l1", C.c_ubyte), ("l2", C.c_ubyte), ("ptr", C.c_ushort)]


X.XkbGetState.argtypes = [P, U, C.POINTER(XkbState)]
st = XkbState(); X.XkbGetState(d, 0x100, C.byref(st))
print(f"XKB group={st.group} locked_mods=0x{st.locked_mods:02x} (Lock=caps 0x02, Mod2=num 0x10) mods=0x{st.mods:02x}")
lo, hi, per = I(), I(), I(); X.XDisplayKeycodes(d, C.byref(lo), C.byref(hi))
km = X.XGetKeyboardMapping(d, lo.value, hi.value - lo.value + 1, C.byref(per))
spare = [lo.value + i for i in range(hi.value - lo.value + 1) if not any(km[i * per.value + j] for j in range(per.value))]
print(f"keycodes {lo.value}..{hi.value}, keysyms per code {per.value}, spare codes {len(spare)}: {spare}")


class Cur(C.Structure):
    _fields_ = [("x", C.c_short), ("y", C.c_short), ("width", C.c_ushort), ("height", C.c_ushort), ("xhot", C.c_ushort),
                ("yhot", C.c_ushort), ("serial", UL), ("pixels", C.POINTER(UL)), ("atom", UL), ("name", C.c_char_p)]


XF.XFixesGetCursorImage.restype = C.POINTER(Cur); XF.XFixesGetCursorImage.argtypes = [P]
t = time.perf_counter()
for _ in range(100):
    cur = XF.XFixesGetCursorImage(d).contents
    X.XFree.argtypes = [P]
print(f"cursor image {cur.width}x{cur.height} hot=({cur.xhot},{cur.yhot}) pos=({cur.x},{cur.y}); one XFixesGetCursorImage call {(time.perf_counter() - t) * 10:.2f} ms")
for sel in (b"CLIPBOARD", b"PRIMARY", b"CLIPBOARD_MANAGER"):
    owner = X.XGetSelectionOwner(d, X.XInternAtom(d, sel, 0))
    print(f"selection {sel.decode()}: {'owned' if owner else 'no owner'} (content not read)")


class Saver(C.Structure):
    _fields_ = [("window", UL), ("state", I), ("kind", I), ("til_or_since", UL), ("idle", UL), ("eventMask", UL)]


SS.XScreenSaverAllocInfo.restype = C.POINTER(Saver); SS.XScreenSaverQueryInfo.argtypes = [P, UL, C.POINTER(Saver)]
s = SS.XScreenSaverAllocInfo(); SS.XScreenSaverQueryInfo(d, root, s)
print(f"XScreenSaver idle {s.contents.idle / 1000:.0f} s, state {s.contents.state}")


class Mask(C.Structure):
    _fields_ = [("deviceid", I), ("mask_len", I), ("mask", C.POINTER(C.c_ubyte))]


class Cookie(C.Structure):
    _fields_ = [("type", I), ("serial", UL), ("send_event", I), ("display", P), ("extension", I), ("evtype", I), ("cookie", U), ("data", P)]


class Ev(C.Structure):
    _fields_ = [("pad", C.c_long * 24)]


XI.XIQueryVersion.argtypes = [P, C.POINTER(I), C.POINTER(I)]; XI.XISelectEvents.argtypes = [P, UL, C.POINTER(Mask), I]
ma, mi = I(2), I(2)
print("XIQueryVersion status", XI.XIQueryVersion(d, C.byref(ma), C.byref(mi)), f"server XI {ma.value}.{mi.value}")
bits = (C.c_ubyte * 4)()
for ev in (13, 15, 17):
    bits[ev >> 3] |= 1 << (ev & 7)
print("XISelectEvents raw on root:", XI.XISelectEvents(d, root, C.byref(Mask(1, 4, bits)), 1)); X.XSync(d, 0)
end, n, ev_ = time.time() + 5, 0, Ev()
while time.time() < end:
    while X.XPending(d):
        X.XNextEvent(d, C.byref(ev_)); n += C.cast(C.byref(ev_), C.POINTER(Cookie)).contents.type == 35
    time.sleep(0.05)
print("raw events from anybody in 5 s:", n)
