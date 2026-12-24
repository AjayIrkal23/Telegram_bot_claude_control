"""3: what tmux asks the terminal on attach, and the Esc delay with and without answers."""
import os, re, sys
from h import *

print("tmux:", subprocess.run([TMUX, "-V"], capture_output=True, text=True).stdout.strip())
LOG = os.path.join(HERE, "in.log")
QUERY = rb"\x1b\[(?:[>=]?\d*c|>\d*q|\?\d+(?:;\d+)*\$p|\d*n|\?6n|\?996n|\?u|\d+t)|\x1b\]\d+(?:;\d+)?;\?(?:\x07|\x1b\\)|\x1bP\+q[0-9a-fA-F;]+\x1b\\"
# what xterm.js 5/6 answers (DA1, DA2, OSC 10/11 colour, DECRQM); XTVERSION it may leave unanswered
ANSWERS = {b"\x1b[c": b"\x1b[?1;2c", b"\x1b[>c": b"\x1b[>0;276;0c",
           b"\x1b]10;?\x1b\\": b"\x1b]10;rgb:ffff/ffff/ffff\x1b\\", b"\x1b]11;?\x1b\\": b"\x1b]11;rgb:0000/0000/0000\x1b\\",
           b"\x1b[>q": b"\x1bP>|xterm.js(5.5.0)\x1b\\"}

def run(answer):
    if os.path.exists(LOG):
        os.unlink(LOG)
    new("e", ["env", "-i", "PATH=/usr/bin:/bin", "/usr/bin/python3", "-I", os.path.join(HERE, "reader.py"), LOG])
    time.sleep(0.5)
    c = Client("e"); first = c.read(1.0)
    asked = re.findall(QUERY, first)
    replied = []
    for q in asked:
        if q in ANSWERS and (answer == "all" or q in answer):
            c.send(ANSWERS[q]); replied.append(q)
    time.sleep(0.6); c.read(0.5)
    open(LOG, "wb").close()          # truncate in place: the reader keeps its open file
    start = time.time(); c.send("\x1b")
    while time.time() - start < 2 and not os.path.getsize(LOG):
        time.sleep(0.005)
    ms = 1000 * (time.time() - start)
    print(f"answered {[x.decode('latin1') for x in replied]!s:80} -> lone Esc after {ms:4.0f} ms, pane got {open(LOG,'rb').read()!r}")
    c.close(); t("kill-server")
    return asked

print("queries on attach:", [q.decode("latin1") for q in run([])])
run("all")
run([b"\x1b[c", b"\x1b[>c"])
run([b"\x1b[c", b"\x1b[>c", b"\x1b]10;?\x1b\\", b"\x1b]11;?\x1b\\"])
done()
