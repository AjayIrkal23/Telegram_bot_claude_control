"""15: the bridge is killed; idle detection; a 1 MB paste; the @options that survive for rediscovery."""
import os, signal, subprocess, sys, time
import h
h.CONF = os.path.join(h.HERE, "final.tmux.conf")
from h import *

print("tmux:", subprocess.run([TMUX, "-V"], capture_output=True, text=True).stdout.strip())
run = f"/run/user/{os.getuid()}"
h.CLEAN.update({"XDG_RUNTIME_DIR": run})
unit = f"a3term-i{os.getpid()}"
pane = ["env", "-i", f"XDG_RUNTIME_DIR={run}", "PATH=/usr/bin:/bin", "PS1=$ ", "HISTFILE=/dev/null", "bash", "--norc", "--noprofile"]
new("i", ["systemd-run", "--user", "--scope", "--collect", "--quiet", f"--unit={unit}", "--", *pane]); time.sleep(1.2)
tasks = lambda: subprocess.run(["systemctl", "--user", "show", f"{unit}.scope", "-p", "TasksCurrent", "--value"], capture_output=True, text=True).stdout.strip()
print("processes in the terminal's scope, idle:", tasks(), end="")
keys("i", "sleep 30 &", "Enter"); time.sleep(0.4); print(" | with one background job:", tasks())
t("set-option", "-t", "i", "@folder", "/home/x/a b"); t("set-option", "-t", "i", "@root", "1"); t("set-option", "-t", "i", "@title", "build")

# the bridge: another process that holds the attached client, then dies hard
code = ("import sys,time; sys.path.insert(0, sys.argv[1]); import h; h.CONF=sys.argv[2]; "
        "c=h.Client('i'); c.read(1.0); print(c.p.pid, flush=True); time.sleep(30)")
bridge = subprocess.Popen([sys.executable, "-c", code, HERE, h.CONF], stdout=subprocess.PIPE, text=True)
client = int(bridge.stdout.readline())
print("attached while the bridge lives:", fmt("i", "#{session_attached}"))
bridge.send_signal(signal.SIGKILL); bridge.wait(); time.sleep(0.8)
print("after SIGKILL of the bridge: client process", "alive" if os.path.exists(f"/proc/{client}") and "Z" not in open(f"/proc/{client}/stat").read().split()[2] else "gone",
      "| attached:", fmt("i", "#{session_attached}"), "| session:", t("has-session", "-t", "=i") or "kept")
print("rediscovered:", t("list-sessions", "-F", "#{session_name}|#{@folder}|#{@root}|#{@title}|created=#{session_created}|last_input=#{session_activity}|last_output=#{window_activity}|viewers=#{session_attached}"))
t("kill-session", "-t", "=i"); subprocess.run(["systemctl", "--user", "stop", f"{unit}.scope"], capture_output=True)

# 1 MB paste, through the client pty (chunked, waiting until writable) and through load-buffer
import select
LOG = os.path.join(HERE, "in.log")
big = ("x" * 99 + "\r") * 10485 + "q"
for way in ("client pty", "load-buffer + paste-buffer -p"):
    os.path.exists(LOG) and os.unlink(LOG)
    new("z", ["env", "-i", "PATH=/usr/bin:/bin", "/usr/bin/python3", "-I", os.path.join(HERE, "reader.py"), LOG, "2004"]); time.sleep(0.5)
    c = Client("z"); c.read(1.0); start = time.time()
    if way == "client pty":
        data = memoryview(b"\x1b[200~" + big[:-1].encode() + b"\x1b[201~q")
        os.set_blocking(c.fd, False)
        while data and time.time() - start < 60:
            r, w, _ = select.select([c.fd], [c.fd], [], 1)
            if r:
                try:
                    os.read(c.fd, 65536)
                except OSError:
                    break
            if w:
                try:
                    data = data[os.write(c.fd, data[:4096]):]
                except BlockingIOError:
                    pass
        os.set_blocking(c.fd, True)
    else:
        subprocess.run([TMUX, "-S", SOCK, "load-buffer", "-b", "b", "-"], input=big[:-1].encode(), env=h.CLEAN, timeout=60)
        t("paste-buffer", "-d", "-p", "-b", "b", "-t", "=z:"); keys("z", "q")
    end = time.time() + 20
    while time.time() < end and not (os.path.exists(LOG) and open(LOG, "rb").read().endswith(b"q")):
        c.read(0.3, quiet=0.1)
    got = open(LOG, "rb").read()
    print(f"1 MB paste by {way:30}: pane got {got.count(b'x')} of {big.count('x')} x in {time.time()-start:.1f}s, markers {got.count(bytes([27])+b'[200~')}/{got.count(bytes([27])+b'[201~')}")
    c.close(); t("kill-server")
done()
