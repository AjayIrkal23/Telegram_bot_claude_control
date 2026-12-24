# Private Xvfb only: (a) capture while the screen shrinks, (b) a new client releases a key another left down.
import ctypes as C, os, subprocess, sys, time

assert os.environ.get("DISPLAY") == ":94" and open("/tmp/.X94-lock").read().split()[0] == os.environ["XVFB_PID"]

CAPTURE = """
import ctypes, gi, sys, time
if '--guard' in sys.argv:
    X = ctypes.CDLL('libX11.so.6'); seen = []
    H = ctypes.CFUNCTYPE(ctypes.c_int, ctypes.c_void_p, ctypes.c_void_p)(lambda d, e: seen.append(1) or 0)
    X.XSetErrorHandler(H)
gi.require_version('Gst', '1.0'); from gi.repository import Gst, GLib
Gst.init(None)
p = Gst.parse_launch('ximagesrc use-damage=false startx=0 starty=0 endx=1919 endy=1079 ! video/x-raw,framerate=30/1 ! appsink name=s emit-signals=true sync=false')
n = [0]; sizes = set(); loop = GLib.MainLoop()
def on(s):
    c = s.emit('pull-sample').get_caps().get_structure(0); sizes.add((c.get_value('width'), c.get_value('height'))); n[0] += 1
    return Gst.FlowReturn.OK
p.get_by_name('s').connect('new-sample', on)
b = p.get_bus(); b.add_signal_watch()
b.connect('message::error', lambda _b, m: (print('pipeline error:', m.parse_error()[0].message, flush=True), loop.quit()))
p.set_state(Gst.State.PLAYING)
for t in (1, 2, 3, 4, 5):
    GLib.timeout_add(t * 1000, lambda t=t: (print(f't={t}s frames={n[0]} sizes={sorted(sizes)}', flush=True), False)[1])
GLib.timeout_add(5200, loop.quit); loop.run(); p.set_state(Gst.State.NULL)
"""
cap = subprocess.Popen([sys.executable, "-c", CAPTURE] + sys.argv[1:], stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True)
time.sleep(2.3)
r = subprocess.run("xrandr --output screen --off --fb 1280x720; xrandr | head -1", shell=True, capture_output=True, text=True)
print("screen shrunk ->", r.returncode, r.stdout.strip()[:90], r.stderr.strip()[:90])
out, err = cap.communicate(timeout=20)
print(out.strip()); print("capture exit status:", cap.returncode, "| stderr:", " ".join(err.split())[:260])

X = C.CDLL("libX11.so.6"); T = C.CDLL("libXtst.so.6")
X.XOpenDisplay.restype = C.c_void_p; X.XKeysymToKeycode.argtypes = [C.c_void_p, C.c_ulong]; X.XSync.argtypes = [C.c_void_p, C.c_int]
X.XQueryKeymap.argtypes = [C.c_void_p, C.c_char * 32]; X.XCloseDisplay.argtypes = [C.c_void_p]
T.XTestFakeKeyEvent.argtypes = [C.c_void_p, C.c_uint, C.c_int, C.c_ulong]


def key(down):  # every call is its own client, as after a crash of the sender
    d = X.XOpenDisplay(None); kc = X.XKeysymToKeycode(d, 0xFFE3)
    T.XTestFakeKeyEvent(d, kc, down, 0); X.XSync(d, 0); X.XCloseDisplay(d)


def held():
    d = X.XOpenDisplay(None); km = (C.c_char * 32)(); X.XQueryKeymap(d, km); kc = X.XKeysymToKeycode(d, 0xFFE3)
    X.XCloseDisplay(d); return bool(km[kc // 8][0] >> (kc % 8) & 1)


key(1); a = held(); key(0); b = held(); key(0)
print(f"Control held after client 1 left: {a}; after client 2 sent the release: {b}; a release of a key that is up: no error")

