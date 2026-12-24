"""4: late or doubled terminal replies, and the Esc delay when nobody ever answers."""
import os, re
from h import *

print("tmux:", subprocess.run([TMUX, "-V"], capture_output=True, text=True).stdout.strip())
LOG = os.path.join(HERE, "in.log")
ALL = [b"\x1b[?1;2c", b"\x1b[>0;276;0c", b"\x1bP>|xterm.js(5.5.0)\x1b\\",
       b"\x1b]10;rgb:ffff/ffff/ffff\x1b\\", b"\x1b]11;rgb:0000/0000/0000\x1b\\"]

def attach():
    if os.path.exists(LOG):
        os.unlink(LOG)
    new("e", ["env", "-i", "PATH=/usr/bin:/bin", "/usr/bin/python3", "-I", os.path.join(HERE, "reader.py"), LOG])
    time.sleep(0.5)
    c = Client("e"); c.read(1.0)
    return c

def got(c, label, sends):
    open(LOG, "wb").close()
    for s in sends:
        c.send(s); time.sleep(0.1)
    time.sleep(0.8)
    print(f"{label:55} pane received {open(LOG,'rb').read()!r}")

def esc_ms(c):
    open(LOG, "wb").close()
    start = time.time(); c.send("\x1b")
    while time.time() - start < 2 and not os.path.getsize(LOG):
        time.sleep(0.005)
    return round(1000 * (time.time() - start))

c = attach(); time.sleep(8); print("no reply at all, Esc after 8 s:", esc_ms(c), "ms")
got(c, "replies arriving 10 s late", ALL); print("then Esc:", esc_ms(c), "ms"); c.close(); t("kill-server")
c = attach(); got(c, "replies at once", ALL); got(c, "the same replies a second time", ALL); c.close(); t("kill-server")
done()
