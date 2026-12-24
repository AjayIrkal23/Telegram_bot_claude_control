"""13: the tmux server itself in its own user scope (outlives any service restart), and the socket under XDG_RUNTIME_DIR."""
import os, subprocess, time

HERE = os.path.dirname(os.path.abspath(__file__))
run = f"/run/user/{os.getuid()}"
sock = f"{HERE}/srv.sock"
env = {"HOME": f"{HERE}/home", "PATH": "/usr/bin:/bin", "XDG_RUNTIME_DIR": run, "DBUS_SESSION_BUS_ADDRESS": f"unix:path={run}/bus"}
T = ["tmux", "-S", sock, "-f", f"{HERE}/final.tmux.conf"]
unit = f"a3term-srv{os.getpid()}"
p = subprocess.run(["systemd-run", "--user", "--scope", "--collect", "--quiet", f"--unit={unit}", "--", *T, "new-session", "-d", "-s", "x", "sleep 7778"],
                   env=env, capture_output=True, text=True, timeout=30)
time.sleep(0.8)
pid = subprocess.run([*T, "display-message", "-p", "#{pid}"], env=env, capture_output=True, text=True).stdout.strip()
print("start rc", p.returncode, p.stderr.strip(), "| server cgroup:", open(f"/proc/{pid}/cgroup").read().strip().split("/")[-1])
p2 = subprocess.run(["systemd-run", "--user", "--scope", "--collect", "--quiet", f"--unit={unit}", "--", *T, "new-session", "-d", "-s", "y", "sleep 7779"],
                    env=env, capture_output=True, text=True, timeout=30)
print("same unit name again, server running -> rc", p2.returncode, p2.stderr.strip()[:90])
subprocess.run([*T, "kill-server"], env=env); time.sleep(0.8)
print("after kill-server:", subprocess.run(["systemctl", "--user", "is-active", f"{unit}.scope"], env=env, capture_output=True, text=True).stdout.strip())
os.path.exists(sock) and os.unlink(sock)
