"""19: the real login shell in a pane, with the environment of sessions.in_login_shell; a root scope seen without root."""
import os, subprocess, sys, time
import h
h.CONF = os.path.join(h.HERE, "final.tmux.conf")
from h import *

sys.path.insert(0, "/home/mercy/CODE_FILES/Telegram_bot_claude_control")
sys.dont_write_bytecode = True
os.environ.setdefault("LANG", "C.UTF-8")
import sessions

cmd = sessions.in_login_shell(["true"])          # env -i K=V ... $SHELL -lic true
shell = cmd[-3]
probe = ("print -r -- TERM=$TERM COLORTERM=$COLORTERM LANG=$LANG; print -r -- claude=$(whence -w claude) node=$(whence -p node >/dev/null && echo yes); "
         "print -r -- secretlike=$(env | cut -d= -f1 | grep -E 'TELEGRAM|ALLOWED_USER|DENY_TEXT|TOKEN|SECRET|PASS|API_KEY' | tr '\\n' ',' ); "
         "print -r -- TMUX=${TMUX:+set} SSH_AUTH_SOCK=${SSH_AUTH_SOCK:+set} DISPLAY=$DISPLAY WAYLAND=$WAYLAND_DISPLAY; print READY")
start = time.time()
new("z", [*cmd[:-3], "HISTFILE=/dev/null", shell, "-lic", probe + "; sleep 20"], x=200)
while time.time() - start < 20 and "READY" not in screen("z"):
    time.sleep(0.05)
print(f"login shell {shell} ready in {time.time()-start:.1f} s")
print("\n".join("   " + l for l in screen("z").splitlines() if l.strip()))
done()
print("sockets an ssh agent uses:", [p for p in ("gcr/ssh", "keyring/ssh") if os.path.exists(f"/run/user/{os.getuid()}/{p}")])

sudo = ["sudo", "-A"]
env = dict(os.environ, SUDO_ASKPASS="/home/mercy/.claude/scripts/sudo-askpass.sh")
unit = f"a3term-tc{os.getpid()}"
p = subprocess.Popen([*sudo, "systemd-run", "--scope", "--collect", "--quiet", f"--unit={unit}", "--", "sleep", "4"], env=env)
time.sleep(1.5)
show = subprocess.run(["systemctl", "show", f"{unit}.scope", "-p", "ActiveState", "-p", "TasksCurrent"], capture_output=True, text=True).stdout.split()
print("root scope read without root:", show)
p.wait()
