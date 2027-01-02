"""What a terminal at this PC starts with. Claude and the two logins are started with it, and the terminals of the app."""
from __future__ import annotations

import os
import pwd
import shlex
from contextlib import suppress
from pathlib import Path

RUNTIME = Path(f"/run/user/{os.getuid()}")
X_SOCKETS = Path("/tmp/.X11-unix")


def base_path() -> str:
    """PATH as a desktop login gets it from PAM (/etc/environment: includes /snap/bin)."""
    try:
        for line in Path("/etc/environment").read_text().splitlines():
            if line.startswith("PATH="):
                return line[5:].strip().strip('"')
    except OSError:
        pass
    return "/usr/local/sbin:/usr/local/bin:/usr/sbin:/usr/bin:/sbin:/bin:/usr/games:/usr/local/games:/snap/bin"


def _screens() -> list[str]:
    """The numbers of the X screens that this user's own X server has opened, the lowest first."""
    with suppress(OSError):
        return sorted((s.name[1:] for s in X_SOCKETS.glob("X*") if s.name[1:].isdigit() and s.stat().st_uid == os.getuid()), key=int)
    return []


def _display() -> dict[str, str]:
    """The display of the desktop that he is logged in to: headed browsers and the like open on it, as from a terminal there."""
    if (RUNTIME / "wayland-0").exists():
        env = {"WAYLAND_DISPLAY": "wayland-0"}
        if (X_SOCKETS / "X0").exists():
            env["DISPLAY"] = ":0"
            if auth := sorted(RUNTIME.glob(".mutter-Xwaylandauth.*")):
                env["XAUTHORITY"] = str(auth[-1])
        return env
    key = RUNTIME / "gdm" / "Xauthority"   # a desktop on X11 (girni): the login screen keeps its key here
    if key.exists() and (screens := _screens()):
        return {"DISPLAY": f":{screens[0]}", "XAUTHORITY": str(key)}
    return {}


def login_env() -> dict[str, str]:
    """What a login at this PC has before its rc files run, and nothing of the calling program: its own secrets
    (the bot's .env: TELEGRAM_BOT_TOKEN …) never get in. The terminals of the app start with it too (vpc/agent/term)."""
    env = {k: os.environ[k] for k in ("HOME", "USER", "LOGNAME", "LANG") if k in os.environ}
    env["SHELL"] = os.environ.get("SHELL") or pwd.getpwuid(os.getuid()).pw_shell or "/bin/sh"
    if RUNTIME.is_dir():  # while logged in, or lingering: keyring (gh auth) / dbus
        env["XDG_RUNTIME_DIR"] = str(RUNTIME)
        if (RUNTIME / "bus").exists():
            env["DBUS_SESSION_BUS_ADDRESS"] = f"unix:path={RUNTIME}/bus"
        env |= _display()
    return env | {"TERM": "tmux-256color", "COLORTERM": "truecolor", "PATH": base_path()}  # rc files add the rest


def in_login_shell(command: list[str]) -> list[str]:
    """`command` as if typed in the user's terminal: a fresh login + interactive shell gives the full
    PATH (nvm's npx for MCP servers, go, brew …) and aliases (`claude` = LEAN_CTX_AGENT=1 BASH_ENV=… claude).
    It starts from login_env(), not from the environment of the bot."""
    env = login_env()
    return ["env", "-i", *(f"{k}={v}" for k, v in env.items()), env["SHELL"], "-lic", shlex.join(command)]
