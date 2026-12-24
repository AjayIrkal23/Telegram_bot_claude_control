"""11: root shells in a folder through tmux (sudo -A), what tmux can see of them, and what still runs after closing."""
import os, subprocess, sys, time
import h
h.CONF = os.path.join(h.HERE, "final.tmux.conf")
from h import *

ASK = "/home/mercy/.claude/scripts/sudo-askpass.sh"
SUDO_ENV = dict(os.environ, SUDO_ASKPASS=ASK, HOME="/home/mercy")
folder = os.path.join(HERE, "root dir;#x")
os.makedirs(folder, exist_ok=True)
MARKS = ("7771", "7772", "7773", "7774")

def sudo(*a):
    return subprocess.run(["sudo", "-A", *a], env=SUDO_ENV, capture_output=True, text=True, timeout=30)

def left():
    out = subprocess.run(["ps", "-eo", "pid=,user=,args="], capture_output=True, text=True).stdout.splitlines()
    return [l.split(None, 2) for l in out if any(l.rstrip().endswith(f"sleep {m}") for m in MARKS)]

def survivors():
    return ", ".join(sorted(f"{a[1]}:{a[2]}" for a in left())) or "nothing"

def root_pane(name, wrapper=()):
    cmd = ["env", "-i", "HOME=/home/mercy", "PATH=/usr/bin:/bin", "LANG=C.UTF-8", "TERM=tmux-256color", f"SUDO_ASKPASS={ASK}",
           "/usr/bin/sudo", "-A", "-H", "--", *wrapper, "/usr/bin/env", "HISTFILE=/dev/null", "PS1=# ", "/bin/bash", "--noprofile", "--norc"]
    new(name, cmd, cwd=folder.replace("#", "##") + "/")
    for _ in range(100):
        if screen(name).rstrip().endswith("#"):
            return
        time.sleep(0.1)
    raise SystemExit("no root prompt: " + screen(name))

def jobs(name):
    for line in ("sleep 7771 &", "nohup sleep 7772 >/dev/null 2>&1 &", "setsid -f sleep 7773", "sleep 7774"):
        keys(name, line, "Enter"); time.sleep(0.3)
    time.sleep(0.5)

def run(label, wrapper=(), unit=None):
    root_pane("root", wrapper)
    keys("root", "clear; id -u; pwd; echo HOME=$HOME; tty; echo VARS=$(env | cut -d= -f1 | sort | tr '\\n' ' ')", "Enter"); time.sleep(0.6)
    print(f"--- {label}\n" + "\n".join("    " + l for l in screen("root").splitlines() if l.strip() and not l.startswith("#")))
    print("    tmux sees:", fmt("root", "cmd=#{pane_current_command} path=[#{pane_current_path}] pane_tty=#{pane_tty}"))
    c = Client("root", 100, 33); c.read(1.0)
    keys("root", "clear; tput cols; tput lines; cat /proc/self/cgroup", "Enter"); time.sleep(0.8)
    print("    after a client of 100x33 attached:", [l for l in screen("root").splitlines() if l.strip() and not l.startswith("#")])
    jobs("root")
    print("    running:", survivors())
    t("kill-session", "-t", "=root"); c.close(); time.sleep(2.5)
    print("    after kill-session, still running:", survivors())
    if unit:
        r = sudo("systemctl", "stop", f"{unit}.scope"); time.sleep(1.5)
        print(f"    after systemctl stop {unit}.scope (rc={r.returncode} {r.stderr.strip()}):", survivors())
    for pid, user, args in left():
        sudo("kill", pid)
    time.sleep(0.5)

print("tmux:", subprocess.run([TMUX, "-V"], capture_output=True, text=True).stdout.strip())
run("plain sudo -A -H bash")
unit = f"a3term-{os.getpid()}"
run("sudo -A -H systemd-run --scope bash", ("systemd-run", "--scope", "--collect", "--quiet", f"--unit={unit}", "--"), unit)
print("left over:", survivors(), "| units:", subprocess.run(["systemctl", "list-units", "--all", "--no-legend", "a3term*"], capture_output=True, text=True).stdout.strip() or "none")
done()
