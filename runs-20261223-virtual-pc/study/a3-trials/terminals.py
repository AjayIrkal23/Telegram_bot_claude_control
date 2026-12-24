"""Reference: the terminals of one PC. One tmux session each on a server of their own; every terminal in its own systemd scope."""
import base64, json, os, pwd, secrets, shlex, subprocess
from pathlib import Path

SOCKET = os.environ.get("TERM_SOCKET", "claude-term")
CONF = str(Path(__file__).with_name("term.tmux.conf"))
ME = pwd.getpwuid(os.getuid())                        # the real home and user, whatever the service's env says
RUNTIME = f"/run/user/{os.getuid()}"                  # a system service has no XDG_RUNTIME_DIR: set it
BASE = ["tmux", "-u", "-L", SOCKET, "-f", CONF]       # -u: girni's LANG=en_IN does not contain "UTF-8"
SERVER_ENV = {"HOME": ME.pw_dir, "PATH": "/usr/bin:/bin", "LANG": os.environ.get("LANG") or "C.UTF-8",
              "XDG_RUNTIME_DIR": RUNTIME, "DBUS_SESSION_BUS_ADDRESS": f"unix:path={RUNTIME}/bus"}
ASKPASS = f"{ME.pw_dir}/.claude/scripts/sudo-askpass.sh"
SUDO_ENV = dict(SERVER_ENV, SUDO_ASKPASS=ASKPASS)
VERSION = int(subprocess.run(["systemctl", "--version"], capture_output=True, text=True).stdout.split()[1])
OOM = ["-p", "OOMPolicy=continue"] if VERSION >= 253 else []     # scopes know it since systemd 253 (girni has 249)


def tmux(*args, data: bytes | None = None) -> str:
    p = subprocess.run([*BASE, *args], env=SERVER_ENV, input=data, capture_output=True, timeout=20)
    if p.returncode:
        raise RuntimeError(p.stderr.decode(errors="replace").strip() or f"tmux exited {p.returncode}")
    return p.stdout.decode(errors="replace").rstrip("\n")


def scope(unit: str, *more: str) -> list[str]:
    return ["systemd-run", *more, "--scope", "--collect", "--quiet", f"--unit={unit}", *OOM, "--"]


def ensure_server():
    """An empty server (exit-empty off) in a user scope of its own: no restart of the bot or agent can end it."""
    try:
        tmux("display-message", "-p", "#{pid}")
    except RuntimeError:
        subprocess.run([*scope(f"claude-term-server-{secrets.token_hex(3)}", "--user"), *BASE, "start-server"],
                       env=SERVER_ENV, check=True, capture_output=True, timeout=20)


def create(folder: str, root: bool, title: str, login_env: list[str], shell: str, cols=100, rows=30, root_env=()) -> str:
    """login_env: the `env -i K=V …` part of sessions.in_login_shell (no bot secrets in it)."""
    tid = secrets.token_hex(4)
    unit = f"tgterm-{tid}"
    if root:     # cd inside: the folder may be closed to the user, and tmux -c would silently start elsewhere
        inner = 'cd -- "$1"; shift; exec /usr/bin/env "$@" /bin/bash -l'
        pane = ["env", "-i", f"HOME={ME.pw_dir}", "PATH=/usr/bin:/bin", f"LANG={SERVER_ENV['LANG']}", "TERM=tmux-256color",
                f"SUDO_ASKPASS={ASKPASS}", "/usr/bin/sudo", "-A", "-H", "--", *scope(unit),
                "/bin/bash", "-c", inner, "bash", folder, "COLORTERM=truecolor", *root_env]
        start = "/"
    else:
        if not (os.path.isdir(folder) and os.access(folder, os.X_OK)):
            raise RuntimeError(f"no such folder, or closed to {ME.pw_name}: {folder}")
        pane = [*login_env, *scope(unit, "--user"), shell, "-l"]
        start = folder.replace("#", "##") + "/"            # as in sessions.start()
    meta = base64.b64encode(json.dumps({"folder": folder, "root": root, "title": title}).encode()).decode()
    ensure_server()
    # exec: otherwise the launching /bin/sh stays in front and tmux reports "sh" as the running command
    tmux("new-session", "-d", "-s", tid, "-c", start, "-x", str(cols), "-y", str(rows), "exec " + shlex.join(pane),
         ";", "set-option", "-t", tid, "remain-on-exit", "on", ";", "set-option", "-t", tid, "@meta", meta)
    return tid


FIELDS = ("session_name", "@meta", "session_created", "session_activity", "window_activity", "session_attached",
          "pane_dead", "pane_dead_status", "alternate_on", "mouse_any_flag", "pane_current_command", "pane_current_path")


def listing() -> list[dict]:
    try:
        out = tmux("list-panes", "-a", "-F", "\t".join("#{%s}" % f for f in FIELDS))
    except RuntimeError:
        return []                       # no server = no terminals
    found = []
    for line in out.splitlines():
        row = dict(zip(FIELDS, line.split("\t", len(FIELDS) - 1)))
        if not row.get("@meta"):
            continue
        meta = json.loads(base64.b64decode(row.pop("@meta")))
        unit = f"tgterm-{row['session_name']}.scope"
        args = [] if meta["root"] else ["--user"]
        tasks = subprocess.run(["systemctl", *args, "show", unit, "-p", "TasksCurrent", "--value"], env=SERVER_ENV,
                               capture_output=True, text=True, timeout=10).stdout.strip()
        found.append({**meta, **row, "tasks": int(tasks) if tasks.isdigit() else 0})   # 1 = only the shell: idle
    return found


def history(tid: str, lines: int = 10000) -> str:
    out = tmux("capture-pane", "-p", "-e", "-J", "-t", f"={tid}:", "-S", f"-{lines}", "-E", "-1")
    return "\n".join(line.rstrip(" ") for line in out.split("\n"))    # 3.2a pads joined lines


def paste(tid: str, text: str):
    tmux("load-buffer", "-b", f"tg-{tid}", "-", data=text.encode())
    tmux("paste-buffer", "-d", "-p", "-b", f"tg-{tid}", "-t", f"={tid}:")   # -p: bracketed if the program asked


def attach_argv(tid: str) -> list[str]:
    return [*BASE, "attach", "-t", f"={tid}"]


def close(tid: str, everything: bool = False):
    """Hang up. A root terminal's scope is always stopped (nothing of it may stay); a user's only with `everything`."""
    root = next((t["root"] for t in listing() if t["session_name"] == tid), False)
    tmux("kill-session", "-t", f"={tid}")
    unit = f"tgterm-{tid}.scope"
    if root:
        subprocess.run(["sudo", "-A", "systemctl", "stop", unit], env=SUDO_ENV, capture_output=True, timeout=120)
    elif everything:
        subprocess.run(["systemctl", "--user", "stop", unit], env=SERVER_ENV, capture_output=True, timeout=120)
