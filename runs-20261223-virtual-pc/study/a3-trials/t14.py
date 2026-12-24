"""14: the recommended start: an empty server in a fixed scope (exit-empty off), one scope per terminal, close = hang up + stop."""
import os, subprocess, time

HERE = os.path.dirname(os.path.abspath(__file__))
TMUX = os.environ.get("TMUX_BIN", "/usr/bin/tmux")
run = f"/run/user/{os.getuid()}"
sock = f"{HERE}/rec.sock"
conf = f"{HERE}/rec.tmux.conf"
open(conf, "w").write(open(f"{HERE}/final.tmux.conf").read() + "set -s exit-empty off\n")
env = {"HOME": f"{HERE}/home", "PATH": "/usr/bin:/bin", "LANG": "C.UTF-8", "XDG_RUNTIME_DIR": run,
       "DBUS_SESSION_BUS_ADDRESS": f"unix:path={run}/bus"}
T = [TMUX, "-u", "-S", sock, "-f", conf]
sh = lambda *a: subprocess.run(list(a), env=env, capture_output=True, text=True, timeout=30)
scope = lambda unit, *cmd: ["systemd-run", "--user", "--scope", "--collect", "--quiet", f"--unit={unit}", "--", *cmd]
srv, term = f"a3term-server{os.getpid()}", f"a3term-t{os.getpid()}"

r = sh(*scope(srv, *T, "start-server")); time.sleep(0.5)
pid = sh(*T, "display-message", "-p", "#{pid}").stdout.strip()
print(subprocess.run([TMUX, "-V"], capture_output=True, text=True).stdout.strip(), "| start-server rc", r.returncode,
      "| sessions:", repr(sh(*T, "list-sessions").stdout), "| server scope:", open(f"/proc/{pid}/cgroup").read().strip().split("/")[-1])
pane = " ".join(scope(term, "env", "-i", f"XDG_RUNTIME_DIR={run}", "PATH=/usr/bin:/bin", "PS1=$", "HISTFILE=/dev/null", "bash", "--norc", "--noprofile"))
r = sh(*T, "new-session", "-d", "-s", "t1", "-x", "80", "-y", "24", pane); time.sleep(1.0)
print("terminal started rc", r.returncode, "| pane scope:", open(f"/proc/{sh(*T, 'display-message', '-p', '-t', '=t1:', '#{pane_pid}').stdout.strip()}/cgroup").read().strip().split("/")[-1])
sh(*T, "send-keys", "-t", "=t1:", "setsid -f sleep 7780", "Enter"); time.sleep(0.6)
sh(*T, "kill-session", "-t", "=t1"); sh("systemctl", "--user", "stop", f"{term}.scope"); time.sleep(1.0)
print("after kill-session + stop: leftovers", sh("pgrep", "-af", "^sleep 7780").stdout.strip() or "none",
      "| server still up:", sh(*T, "display-message", "-p", "#{pid}").stdout.strip() == pid)
sh(*T, "kill-server"); time.sleep(0.8)
print("after kill-server: scope", sh("systemctl", "--user", "is-active", f"{srv}.scope").stdout.strip(),
      "| a3term units left:", sh("systemctl", "--user", "list-units", "--all", "--no-legend", "a3term*").stdout.strip() or "none")
os.path.exists(sock) and os.unlink(sock)
