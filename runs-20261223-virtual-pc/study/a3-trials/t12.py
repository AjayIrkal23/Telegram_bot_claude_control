"""12: user terminals: where the pane lands (cgroup), a --user scope per terminal, and closing one for good."""
import os, subprocess, sys, time
import h
h.CONF = os.path.join(h.HERE, "final.tmux.conf")
from h import *

run = f"/run/user/{os.getuid()}"
h.CLEAN.update({"XDG_RUNTIME_DIR": run, "DBUS_SESSION_BUS_ADDRESS": f"unix:path={run}/bus"})   # the bot's service has these
print("tmux:", subprocess.run([TMUX, "-V"], capture_output=True, text=True).stdout.strip())
base = ["env", "-i", f"HOME={HOME}", "PATH=/usr/bin:/bin", "LANG=C.UTF-8", "TERM=tmux-256color", f"XDG_RUNTIME_DIR={run}",
        f"DBUS_SESSION_BUS_ADDRESS=unix:path={run}/bus", "HISTFILE=/dev/null", "PS1=$ "]
unit = f"a3term-u{os.getpid()}"
cg = lambda pid: open(f"/proc/{pid}/cgroup").read().split("::")[1].strip().split("/")[-1]

def alive():
    return [l for l in subprocess.run(["pgrep", "-af", "^sleep 777"], capture_output=True, text=True).stdout.splitlines()]

new("plain", [*base, "bash", "--noprofile", "--norc"]); time.sleep(0.6)
print("plain pane cgroup:", cg(fmt("plain", "#{pane_pid}")), "| server:", cg(t("display-message", "-p", "#{pid}")))
new("s", [*base, "systemd-run", "--user", "--scope", "--collect", "--quiet", f"--unit={unit}", "-p", "OOMPolicy=continue",
          "--", "bash", "--noprofile", "--norc"]); time.sleep(1.2)
print("scoped pane cgroup:", cg(fmt("s", "#{pane_pid}")), "| cmd:", fmt("s", "#{pane_current_command}"), "| path kept:", fmt("s", "#{pane_current_path}") == HERE)
for line in ("sleep 7775 &", "nohup sleep 7776 >/dev/null 2>&1 &", "setsid -f sleep 7777"):
    keys("s", line, "Enter"); time.sleep(0.3)
print("running:", [a.split(None, 1)[1] for a in alive()])
t("kill-session", "-t", "=s"); time.sleep(1.5)
print("after kill-session:", [a.split(None, 1)[1] for a in alive()])
r = subprocess.run(["systemctl", "--user", "stop", f"{unit}.scope"], capture_output=True, text=True); time.sleep(1.0)
print(f"after systemctl --user stop (rc={r.returncode}):", [a.split(None, 1)[1] for a in alive()] or "nothing")
for a in alive():
    os.kill(int(a.split()[0]), 15)
print("units left:", subprocess.run(["systemctl", "--user", "list-units", "--all", "--no-legend", "a3term*"], capture_output=True, text=True).stdout.strip() or "none")
done()
