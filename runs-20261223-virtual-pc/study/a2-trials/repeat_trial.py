# Private Xvfb only: does the server repeat a key that XTest holds, and what does a second press do?
import ctypes as C, os, time

assert os.environ.get("DISPLAY") == ":94" and open("/tmp/.X94-lock").read().split()[0] == os.environ["XVFB_PID"]
import gi
gi.require_version("Gtk", "3.0")
from gi.repository import Gtk

X = C.CDLL("libX11.so.6"); T = C.CDLL("libXtst.so.6")
X.XOpenDisplay.restype = C.c_void_p; X.XKeysymToKeycode.argtypes = [C.c_void_p, C.c_ulong]; X.XSync.argtypes = [C.c_void_p, C.c_int]
T.XTestFakeKeyEvent.argtypes = [C.c_void_p, C.c_uint, C.c_int, C.c_ulong]
T.XTestFakeMotionEvent.argtypes = [C.c_void_p, C.c_int, C.c_int, C.c_int, C.c_ulong]
T.XTestFakeButtonEvent.argtypes = [C.c_void_p, C.c_uint, C.c_int, C.c_ulong]
d = X.XOpenDisplay(None); a = X.XKeysymToKeycode(d, 0x61)
win = Gtk.Window(); entry = Gtk.Entry(); win.add(entry); win.set_default_size(800, 100); win.show_all()


def pump(sec):
    end = time.time() + sec
    while time.time() < end:
        while Gtk.events_pending():
            Gtk.main_iteration_do(False)
        time.sleep(0.005)


def key(down):
    T.XTestFakeKeyEvent(d, a, down, 0); X.XSync(d, 0)


pump(0.5); T.XTestFakeMotionEvent(d, -1, 400, 50, 0); T.XTestFakeButtonEvent(d, 1, 1, 0); T.XTestFakeButtonEvent(d, 1, 0, 0); X.XSync(d, 0); pump(0.3)
key(1); pump(1.5); key(0); pump(0.3)
print("held 1.5 s ->", len(entry.get_text()), "characters")
entry.set_text(""); key(1); key(1); key(1); pump(0.1); key(0); pump(0.3)
print("three presses within 0.1 s without a release ->", len(entry.get_text()), "characters")
