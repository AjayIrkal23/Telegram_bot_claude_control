"""sessions.login_env(): what a login at this PC has, used by the bot for Claude and by the terminals of the app."""
import importlib
import os
import pwd
import shlex
from pathlib import Path

import pytest

import sessions


def as_it_was(command: list[str]) -> list[str]:
    """sessions.in_login_shell as it stood on 23 December, before its environment became a function of its own, and
    with what was added since: the display of a desktop on X11, whose key the login screen keeps (girni)."""
    env = {k: os.environ[k] for k in ("HOME", "USER", "LOGNAME", "LANG") if k in os.environ}
    env["SHELL"] = os.environ.get("SHELL") or pwd.getpwuid(os.getuid()).pw_shell or "/bin/sh"
    runtime = Path(f"/run/user/{os.getuid()}")
    if runtime.is_dir():
        env["XDG_RUNTIME_DIR"] = str(runtime)
        if (runtime / "bus").exists():
            env["DBUS_SESSION_BUS_ADDRESS"] = f"unix:path={runtime}/bus"
        if (runtime / "wayland-0").exists():
            env["WAYLAND_DISPLAY"] = "wayland-0"
            if Path("/tmp/.X11-unix/X0").exists():
                env["DISPLAY"] = ":0"
                if auth := sorted(runtime.glob(".mutter-Xwaylandauth.*")):
                    env["XAUTHORITY"] = str(auth[-1])
        elif (key := runtime / "gdm" / "Xauthority").exists():
            own = [int(one.name[1:]) for one in Path("/tmp/.X11-unix").glob("X*")
                   if one.name[1:].isdigit() and one.stat().st_uid == os.getuid()]
            if own:
                env |= {"DISPLAY": f":{min(own)}", "XAUTHORITY": str(key)}
    env |= {"TERM": "tmux-256color", "COLORTERM": "truecolor", "PATH": sessions._base_path()}
    return ["env", "-i", *(f"{k}={v}" for k, v in env.items()), env["SHELL"], "-lic", shlex.join(command)]


@pytest.mark.parametrize("given", [
    {}, {"SHELL": None}, {"SHELL": "/bin/bash", "LANG": "en_IN"}, {"HOME": None, "USER": None, "LOGNAME": None, "LANG": None},
    {"TELEGRAM_BOT_TOKEN": "leak-me", "PATH": "/nowhere"}])
def test_the_command_is_the_same_item_by_item(monkeypatch, given):
    for name, value in given.items():
        monkeypatch.delenv(name, raising=False) if value is None else monkeypatch.setenv(name, value)
    for command in (["claude", "--name", "a b;c"], ["sh", "-c", 'echo "$1"', "_", "x'y"], ["true"]):
        assert sessions.in_login_shell(command) == as_it_was(command)
        env = sessions.login_env()
        assert sessions.in_login_shell(command) == ["env", "-i", *(f"{k}={v}" for k, v in env.items()), env["SHELL"],
                                                    "-lic", shlex.join(command)]


def test_the_socket_of_the_sessions_can_be_another_one(monkeypatch):
    assert os.environ.get("CLAUDE_RC_SOCKET") is None and sessions.SOCKET == "claude-rc"
    monkeypatch.setenv("CLAUDE_RC_SOCKET", "claude-rc-of-a-test")
    try:
        assert importlib.reload(sessions).SOCKET == "claude-rc-of-a-test"
        monkeypatch.setenv("CLAUDE_RC_SOCKET", "")
        assert importlib.reload(sessions).SOCKET == "claude-rc"
    finally:
        monkeypatch.delenv("CLAUDE_RC_SOCKET")
        importlib.reload(sessions)
