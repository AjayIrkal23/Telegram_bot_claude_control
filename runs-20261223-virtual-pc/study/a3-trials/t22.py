"""22: terminals.py and bridge.py end to end: a user and a root terminal, weird folder, list, history, paste, close."""
import asyncio, os, shutil, subprocess, sys, time

HERE = os.path.dirname(os.path.abspath(__file__))
os.environ["TERM_SOCKET"] = "a3term-ref"
TMUX_BIN = os.environ.get("TMUX_BIN")
if TMUX_BIN:                                   # the 22.04 tmux first in PATH
    os.environ["PATH"] = os.path.dirname(TMUX_BIN) + ":" + os.environ["PATH"]
shutil.copy(os.path.join(HERE, "final.tmux.conf"), os.path.join(HERE, "term.tmux.conf"))
open(os.path.join(HERE, "term.tmux.conf"), "a").write("set -s exit-empty off\nset -g default-shell /bin/sh\n")
os.environ.update({"HOME": os.path.join(HERE, "home"), "SHELL": "/bin/bash"})     # no rc files of the real home
os.environ.setdefault("LANG", "C.UTF-8")
sys.path.insert(0, "/home/mercy/CODE_FILES/Telegram_bot_claude_control"); sys.dont_write_bytecode = True
import sessions, terminals, bridge
if TMUX_BIN:
    terminals.BASE[0] = TMUX_BIN
    terminals.SERVER_ENV["PATH"] = os.path.dirname(TMUX_BIN) + ":/usr/bin:/bin"

login = sessions.in_login_shell(["true"])[:-3]
login = [a for a in login if not a.startswith("PS1=")] + ["HISTFILE=/dev/null", "PS1=$ "]
folder = os.path.join(HERE, "a b ;#(touch PWNED)")
os.makedirs(folder, exist_ok=True)

async def use(tid, commands, expect):
    got = bytearray()
    v = bridge.Viewer(terminals.attach_argv(tid), {"HOME": HERE, "PATH": "/usr/bin:/bin", "TERM": "xterm-256color", "LANG": "C.UTF-8"},
                      90, 30, lambda b: (got.extend(b), v.ack(len(b))))
    await asyncio.sleep(1.2)
    for c in commands:
        v.write(c.encode() + b"\r"); await asyncio.sleep(0.5)
    v.close(); await asyncio.sleep(0.3)
    return [e for e in expect if e.encode() in got]

async def main():
    print(subprocess.run([terminals.BASE[0], "-V"], capture_output=True, text=True).stdout.strip(), "| systemd", terminals.VERSION)
    u = terminals.create(folder, False, "user one", login, "/bin/bash")
    r = terminals.create("/root", True, "root one", login, "/bin/bash", root_env=("HISTFILE=/dev/null",))
    time.sleep(1.5)
    print("user terminal shows:", await use(u, ["pwd", "id -un", "setsid -f sleep 7790"], ["a b ;#(touch PWNED)", "mercy"]))
    print("root terminal shows:", await use(r, ["pwd", "id -un", "setsid -f sleep 7791", "sleep 7792 &"], ["/root", "root"]))
    for t in terminals.listing():
        print(f"  {t['title']:8} root={t['root']!s:5} folder ok={t['folder'] in (folder, '/root')} cmd={t['pane_current_command']:5} "
              f"path=[{os.path.basename(t['pane_current_path'])}] tasks={t['tasks']} viewers={t['session_attached']}")
    shown = lambda: (terminals.history(u, 100) + "\n" + terminals.tmux("capture-pane", "-p", "-t", f"={u}:") + "\n").split("\n")
    terminals.paste(u, "echo pasted-one\necho pasted-two\n"); time.sleep(0.6)
    before = [w for w in ("pasted-one", "pasted-two") if w in shown()]
    terminals.tmux("send-keys", "-t", f"={u}:", "Enter"); time.sleep(0.6)
    print(f"paste of two lines: run before Enter {before}, after Enter {[w for w in ('pasted-one', 'pasted-two') if w in shown()]}")
    left = lambda: subprocess.run(["pgrep", "-af", "^sleep 779"], capture_output=True, text=True).stdout.split("\n")[:-1]
    terminals.close(r); time.sleep(1)
    print("after closing the root terminal:", [l.split(None, 1)[1] for l in left()])
    terminals.close(u); time.sleep(1)
    print("after closing the user terminal (like a desktop terminal):", [l.split(None, 1)[1] for l in left()])
    u2 = terminals.create(folder, False, "user two", login, "/bin/bash"); time.sleep(1.2)
    await use(u2, ["setsid -f sleep 7793"], [])
    terminals.close(u2, everything=True); time.sleep(1)
    print("user terminal closed with everything=True:", [l.split(None, 1)[1] for l in left()])
    for l in left():
        os.kill(int(l.split()[0]), 15)
    print("server still up with no terminals:", terminals.listing() == [] and bool(terminals.tmux("display-message", "-p", "#{pid}")))
    terminals.tmux("kill-server"); time.sleep(0.8)
    print("PWNED:", any(f == "PWNED" for _, _, fs in os.walk(HERE) for f in fs), "| units left:",
          [subprocess.run(["systemctl", *a, "list-units", "--all", "--no-legend", "tgterm*", "claude-term-server*"], capture_output=True,
                          text=True, env=terminals.SERVER_ENV).stdout.strip() for a in ([], ["--user"])])

asyncio.run(main())
