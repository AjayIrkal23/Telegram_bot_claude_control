"""23 (run as root): the other root design, a tmux server owned by root; same bridge.py, no sudo inside the pane."""
import asyncio, os, shlex, shutil, subprocess, sys, tempfile, time

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE); sys.dont_write_bytecode = True
import bridge

d = tempfile.mkdtemp(prefix="a3root.")                       # 0700, root's own
shutil.copy(f"{HERE}/final.tmux.conf", f"{d}/conf")          # a root tmux must never read a file the user can change
open(f"{d}/conf", "a").write("set -s exit-empty off\nset -g default-shell /bin/sh\n")
env = {"PATH": "/usr/sbin:/usr/bin:/sbin:/bin", "LANG": "C.UTF-8", "HOME": "/root"}
T = ["tmux", "-u", "-S", f"{d}/s", "-f", f"{d}/conf"]
run = lambda *a: subprocess.run(list(a), env=env, capture_output=True, text=True, timeout=30).stdout.strip()
scope = lambda u: ["systemd-run", "--scope", "--collect", "--quiet", f"--unit={u}", "--"]
server, unit = f"a3term-rs{os.getpid()}", f"a3term-rt{os.getpid()}"

async def main():
    run(*scope(server), *T, "start-server")
    pane = ["env", "-i", "HOME=/root", "PATH=/usr/sbin:/usr/bin:/sbin:/bin", "LANG=C.UTF-8", "TERM=tmux-256color",
            "HISTFILE=/dev/null", "PS1=# ", "bash", "--noprofile", "--norc"]
    run(*T, "new-session", "-d", "-s", "r", "-c", "/root", "exec " + shlex.join([*scope(unit), *pane]))
    time.sleep(1.0)
    got = bytearray()
    v = bridge.Viewer([*T, "attach", "-t", "=r"], dict(env, TERM="xterm-256color"), 90, 30, lambda b: (got.extend(b), v.ack(len(b))))
    await asyncio.sleep(1.0)
    v.write(b"id -un; pwd; cd /var/lib; sleep 7794 &\r"); await asyncio.sleep(0.8)
    print("viewer of a root tmux shows root and /root:", b"root\r" in got and b"/root" in got)
    print("tmux sees:", run(*T, "display-message", "-p", "-t", "=r:", "cmd=#{pane_current_command} path=#{pane_current_path}"),
          "| tasks:", run("systemctl", "show", f"{unit}.scope", "-p", "TasksCurrent", "--value"))
    v.close(); await asyncio.sleep(0.3)
    run(*T, "kill-session", "-t", "=r"); run("systemctl", "stop", f"{unit}.scope"); await asyncio.sleep(1.0)
    print("after close: leftovers", subprocess.run(["pgrep", "-af", "^sleep 7794"], capture_output=True, text=True).stdout.strip() or "none")
    run(*T, "kill-server"); await asyncio.sleep(0.8)
    shutil.rmtree(d)
    print("units left:", run("systemctl", "list-units", "--all", "--no-legend", "a3term*") or "none", "| dir removed:", not os.path.exists(d))

asyncio.run(main())
