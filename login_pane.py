"""The pane in which a login waits for him (`claude auth login` in account.py, `gh auth login` in github.py): begun anew, one at a
time over the chat and the app, ended with all that it started, and how it ended."""
from __future__ import annotations

import signal
from pathlib import Path

import processes
import sessions


def alone(name: str):
    """One at a time for the login `name`: the chat and the app may begin or feed it at the same moment."""
    return processes.alone(sessions.lock_file(name))


async def end(name: str) -> None:
    """Ends the login `name` at once and with everything it started: tmux only hangs up, and what ignores that would stay for good."""
    _, info = await sessions._tmux("display-message", "-p", "-t", f"={name}:", "#{pane_pid} #{pane_dead}")
    pid, dead = (info.split() + ["", ""])[:2]
    left = processes.with_children(int(pid)) if pid.isdigit() and dead == "0" else {}
    await sessions._tmux("kill-session", "-t", f"={name}")
    for number in (signal.SIGTERM, signal.SIGKILL):
        if await processes.wait_gone(left, 1):
            return
        processes.signal_all(left, number)


async def begin(name: str, script: str) -> None:
    """Ends an unfinished login `name` and runs `script` in a new pane as if typed in his terminal. What it prints stays when it
    has ended. The caller holds alone(name)."""
    await end(name)
    code, out = await sessions.new_session(name, f"{Path.home()}/", sessions.in_login_shell(["sh", "-c", script]))
    if code:
        raise RuntimeError(out.strip() or f"tmux exited {code}")


async def outcome(name: str) -> str | None:
    """How the program of the login `name` ended: its exit code, "" when a signal ended it, None while it runs.
    LookupError: there is no such pane."""
    async def look() -> list[str]:
        code, out = await sessions._tmux("display-message", "-p", "-t", f"={name}:", "#{pane_dead},#{pane_dead_status},#{pane_pid}")
        seen = out.strip().split(",")
        if code or len(seen) != 3 or not seen[0]:   # while other sessions run, tmux answers for a pane that is not there with empty fields
            raise LookupError(name)
        return seen

    dead, status, pid = await look()
    if dead != "1":
        return None
    if not status and pid.isdigit():
        if processes.uncollected(int(pid)):
            # tmux 3.2 (Ubuntu 22.04) misses now and then that a program has ended; the end of any child makes it look
            await sessions._tmux("run-shell", "true")
        elif processes.started(int(pid)):
            return None        # the pane has closed, its program is still on its way out
        status = (await look())[1]   # tmux may have noted it between the first look and now
    return status
