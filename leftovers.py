"""For tests that start real programs in a tmux server of their own: nothing of them stays, however the run ends."""
from __future__ import annotations

import os
import signal
import subprocess
import sys
import time
from pathlib import Path

import processes


def programs(home: Path) -> dict[int, str]:
    """pid -> command line of every program that has `home` as its home folder."""
    found = {}
    for folder in Path("/proc").glob("[0-9]*"):
        try:
            if f"HOME={home}".encode() in (folder / "environ").read_bytes().split(b"\0") and processes.started(int(folder.name)):
                found[int(folder.name)] = (folder / "cmdline").read_bytes().replace(b"\0", b" ").decode(errors="replace")
        except OSError:  # it has just ended, or is somebody else's
            continue
    return found


def end_server(socket: str) -> None:
    """Ends the tmux server `socket` and all that runs in it, also what ignores the hang-up."""
    asked = subprocess.run(["tmux", "-L", socket, "display-message", "-p", "#{pid}"], capture_output=True, text=True)
    left = {pid: processes.started(pid) for pid in processes.descendants(int(asked.stdout))} if asked.stdout.strip().isdigit() else {}
    subprocess.run(["tmux", "-L", socket, "kill-server"], capture_output=True)
    for n in range(40):
        if not processes.alive(left):
            break
        if n == 10:
            processes.signal_all(left, signal.SIGKILL)
        time.sleep(0.05)
    for file in (socket, *(lock.name for lock in Path(f"/tmp/tmux-{os.getuid()}").glob(f"{socket}.*.lock"))):
        Path(f"/tmp/tmux-{os.getuid()}/{file}").unlink(missing_ok=True)


def guard(socket: str) -> subprocess.Popen:
    """A program that does the same when this one is gone, whatever ended it: then nobody holds the pipe any more. It waits a
    second, because a session may just be on its way."""
    line = "import sys, time, leftovers; sys.stdin.read(); time.sleep(1); leftovers.end_server(sys.argv[1])"
    return subprocess.Popen([sys.executable, "-c", line, socket], cwd=Path(__file__).parent, stdin=subprocess.PIPE, start_new_session=True,
                            stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)


def release(guarding: subprocess.Popen) -> None:
    """The run has cleaned up itself."""
    guarding.kill()
    guarding.wait()
    guarding.stdin.close()
