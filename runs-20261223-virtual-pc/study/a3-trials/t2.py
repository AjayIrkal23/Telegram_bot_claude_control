"""2: mouse, bracketed paste, keys and Esc delay, through an attached client, mouse option off."""
import os, re, sys
from h import *

print("tmux:", subprocess.run([TMUX, "-V"], capture_output=True, text=True).stdout.strip())
LOG = os.path.join(HERE, "in.log")

def scene(label, modes, sends):
    if os.path.exists(LOG):
        os.unlink(LOG)
    new("m", ["env", "-i", "PATH=/usr/bin:/bin", "LANG=C.UTF-8", "/usr/bin/python3", "-I", os.path.join(HERE, "reader.py"), LOG, *modes])
    time.sleep(0.6)
    c = Client("m")
    first = c.read(1.5)
    on = sorted({int(x) for x in re.findall(rb"\x1b\[\?(1000|1002|1003|1005|1006|2004)h", first)})
    for d in sends:
        c.send(d); time.sleep(0.15)
    c.send("q"); time.sleep(0.4)
    got = open(LOG, "rb").read() if os.path.exists(LOG) else b""
    print(f"{label}\n   client terminal is told to enable: {on}\n   pane received: {got!r}")
    c.close(); t("kill-server")

click, wheel = "\x1b[<0;10;5M\x1b[<0;10;5m", "\x1b[<64;10;5M"
scene("app asks mouse (1000+1006)", ["1000", "1006"], [click, wheel])
scene("app asks no mouse         ", [], [click, wheel])
paste = "\x1b[200~line1\r\nline2\x1b[201~"
scene("app asks bracketed paste  ", ["2004"], [paste])
scene("app asks no paste mode    ", [], [paste])
scene("keys: Up, Ctrl-C, Ctrl-D, Tab, Esc, Alt-x, UTF-8", [], ["\x1b[A", "\x03", "\x04", "\t", "\x1b", "\x1bx", "é日"])

# paste through tmux's own buffer (for a Paste button): -p brackets it only if the app asked
for modes in (["2004"], []):
    if os.path.exists(LOG):
        os.unlink(LOG)
    new("p", ["env", "-i", "PATH=/usr/bin:/bin", "LANG=C.UTF-8", "/usr/bin/python3", "-I", os.path.join(HERE, "reader.py"), LOG, *modes])
    time.sleep(0.6)
    p = subprocess.run([TMUX, "-S", SOCK, "load-buffer", "-b", "clip", "-"], input="pasted\nsecond é q".encode(), env=CLEAN)
    print("load-buffer rc", p.returncode, "| paste-buffer:", t("paste-buffer", "-d", "-p", "-r", "-b", "clip", "-t", "=p:") or "ok")
    time.sleep(0.5)
    print(f"   paste-buffer -p, app {'asks' if modes else 'does not ask'} 2004 -> {open(LOG, 'rb').read()!r}")
    t("kill-server")

# Esc delay: how long after a lone Esc does the pane get it
for esc in ("10", "500"):
    if os.path.exists(LOG):
        os.unlink(LOG)
    new("e", ["env", "-i", "PATH=/usr/bin:/bin", "/usr/bin/python3", "-I", os.path.join(HERE, "reader.py"), LOG])
    t("set", "-sg", "escape-time", esc); time.sleep(0.5)
    c = Client("e"); c.read(1.0)
    start = time.time(); c.send("\x1b")
    while time.time() - start < 2 and not (os.path.exists(LOG) and os.path.getsize(LOG)):
        time.sleep(0.005)
    print(f"lone Esc reaches the pane after {1000 * (time.time() - start):.0f} ms with escape-time {esc}")
    c.close(); t("kill-server")
done()
