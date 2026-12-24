"""A desktop session of the test's own for the trash: a home folder and a session bus that nobody else uses. His own trash
is never met: `private_desktop` is the environment that every program of the area gets."""
import os
import signal
import subprocess
import time
from pathlib import Path

import pytest


@pytest.fixture
def private_desktop(tmp_path):
    home, runtime = tmp_path / "home", tmp_path / "rt"
    (home / ".local/share").mkdir(parents=True)
    runtime.mkdir(mode=0o700)
    env = {"HOME": str(home), "XDG_DATA_HOME": f"{home}/.local/share", "XDG_CONFIG_HOME": f"{home}/.config",
           "XDG_CACHE_HOME": f"{home}/.cache", "XDG_RUNTIME_DIR": str(runtime), "PATH": "/usr/bin:/bin",
           "GVFS_DISABLE_FUSE": "1", "LANG": "C.UTF-8"}
    bus = subprocess.Popen(["dbus-daemon", "--session", "--nofork", "--print-address=1", f"--address=unix:path={runtime}/bus"],
                           env=env, stdout=subprocess.PIPE, stderr=subprocess.DEVNULL, text=True, start_new_session=True)
    env["DBUS_SESSION_BUS_ADDRESS"] = bus.stdout.readline().strip()
    yield env
    os.killpg(bus.pid, signal.SIGTERM)
    bus.wait(timeout=10)
    # what the bus started goes when its bus is gone; what does not is ended, so that nothing of a test stays
    for _ in range(50):
        left = [pid for pid in _whose(str(home))]
        if not left:
            return
        time.sleep(0.1)
    for pid in left:
        os.kill(pid, signal.SIGKILL)


def _whose(home: str) -> list[int]:
    found = []
    for entry in Path("/proc").iterdir():
        try:
            if entry.name.isdigit() and f"HOME={home}\0".encode() in (entry / "environ").read_bytes():
                found.append(int(entry.name))
        except OSError:
            pass
    return found
