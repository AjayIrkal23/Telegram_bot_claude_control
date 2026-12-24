"""8: does every key reach the program (tmux prefix off), what -J adds on each version, and the config that does it."""
import os, sys, time
from h import *

print("tmux:", subprocess.run([TMUX, "-V"], capture_output=True, text=True).stdout.strip())
LOG = os.path.join(HERE, "in.log")

def through(extra_conf):
    if os.path.exists(LOG):
        os.unlink(LOG)
    new("k", ["env", "-i", "PATH=/usr/bin:/bin", "/usr/bin/python3", "-I", os.path.join(HERE, "reader.py"), LOG])
    for line in extra_conf:
        r = t(*line.split())
        if r.startswith("ERR"):
            print("   ", line, "->", r)
    time.sleep(0.4)
    c = Client("k"); c.read(1.0)
    for key in ("\x02", "c", "\x02", "d", "\x01", "\x0c", "q"):
        c.send(key); time.sleep(0.05)
    time.sleep(0.5)
    print(f"  sent ^B c ^B d ^A ^L -> pane got {open(LOG,'rb').read()!r}; windows={t('display-message','-p','#{session_windows}')} client attached={c.p.poll() is None}")
    c.close(); t("kill-server")

print("default config:"); through([])
print("prefix None + unbind -a:"); through(["set -g prefix None", "set -g prefix2 None", "unbind -a -T prefix", "unbind -a -T root", "unbind -a -T copy-mode", "unbind -a -T copy-mode-vi"])
new("j"); time.sleep(0.4)
keys("j", "echo abc", "Enter"); keys("j", "clear; seq 1 60", "Enter"); time.sleep(0.5)
for flags in (("-e",), ("-e", "-J")):
    lines = screen("j", *flags, "-S", "-100", "-E", "-1").splitlines()
    print(f"  capture-pane {' '.join(flags):6}: {len(lines)} lines, third = {lines[2]!r}")
t("kill-server")
done()
