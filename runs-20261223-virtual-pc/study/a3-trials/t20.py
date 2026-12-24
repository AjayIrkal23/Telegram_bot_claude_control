"""20: a folder only root may enter; newlines of paste-buffer; how many tasks the real idle zsh holds in its scope."""
import os, subprocess, sys, time
import h
h.CONF = os.path.join(h.HERE, "final.tmux.conf")
from h import *

ASK = "/home/mercy/.claude/scripts/sudo-askpass.sh"
ROOT = ["env", "-i", "HOME=/home/mercy", "PATH=/usr/bin:/bin", "LANG=C.UTF-8", "TERM=tmux-256color", f"SUDO_ASKPASS={ASK}", "/usr/bin/sudo", "-A", "-H", "--"]
ROOT_SH = ["/usr/bin/env", "HISTFILE=/dev/null", "/bin/bash", "--noprofile", "--norc"]
print("tmux:", subprocess.run([TMUX, "-V"], capture_output=True, text=True).stdout.strip())

new("u", ["sh", "-c", "pwd; sleep 9"], cwd="/root/"); time.sleep(0.8)
print("tmux -c /root as the user: no error, the pane starts in", screen("u").strip().splitlines()[0])
new("r", [*ROOT, "/bin/bash", "-c", 'cd -- "$1"; shift; exec "$@"', "sh", "/root", *ROOT_SH]); time.sleep(1.5)
keys("r", "clear; pwd; id -un", "Enter"); time.sleep(0.6)
print("sudo ... bash -c 'cd -- \"$1\"; exec ...':", [l for l in screen("r").splitlines() if l in ("/root", "root")])
t("kill-server")

LOG = os.path.join(HERE, "in.log")
os.path.exists(LOG) and os.unlink(LOG)
new("p", ["env", "-i", "PATH=/usr/bin:/bin", "/usr/bin/python3", "-I", os.path.join(HERE, "reader.py"), LOG]); time.sleep(0.6)
subprocess.run([TMUX, "-S", SOCK, "load-buffer", "-b", "b", "-"], input=b"one\ntwo q", env=CLEAN)
t("paste-buffer", "-d", "-p", "-b", "b", "-t", "=p:"); time.sleep(0.5)
print("paste-buffer -p without -r: pane got", open(LOG, "rb").read())
t("kill-server")

run = f"/run/user/{os.getuid()}"
h.CLEAN.update({"XDG_RUNTIME_DIR": run})
sys.path.insert(0, "/home/mercy/CODE_FILES/Telegram_bot_claude_control"); sys.dont_write_bytecode = True
import sessions
os.environ.setdefault("LANG", "C.UTF-8")
env_cmd = sessions.in_login_shell(["true"])[:-3]                       # env -i K=V ... (without shell, -lic, command)
unit = f"a3term-z{os.getpid()}"
new("z", ["systemd-run", "--user", "--scope", "--collect", "--quiet", f"--unit={unit}", "--", *env_cmd, "HISTFILE=/dev/null", "/usr/bin/zsh", "-l"])
for wait in (3, 12):
    time.sleep(wait if wait == 3 else wait - 3)
    n = subprocess.run(["systemctl", "--user", "show", f"{unit}.scope", "-p", "TasksCurrent", "--value"], capture_output=True, text=True).stdout.strip()
    print(f"idle interactive login zsh after {wait:2} s: TasksCurrent = {n}, foreground = {fmt('z', '#{pane_current_command}')}")
t("kill-session", "-t", "=z"); time.sleep(1); subprocess.run(["systemctl", "--user", "stop", f"{unit}.scope"], capture_output=True)
done()
