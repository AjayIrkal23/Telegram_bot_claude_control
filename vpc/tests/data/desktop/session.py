"""The test's side of the private shell (`shell.py`): start it, and hand the agent's own code its environment instead of
the desktop's."""
import json
import os
import re
import shutil
import subprocess
from pathlib import Path

from vpc.agent import env as programs
from vpc.agent.context import local_ctx

PYTHON = "/usr/bin/python3"
SHELL = str(Path(__file__).with_name("shell.py"))
XVFB = os.environ.get("VPC_XVFB") or shutil.which("Xvfb")


def shell_version() -> int:
    """The major version of this PC's GNOME Shell, 0 without one. It decides which build of the extension runs here."""
    if not shutil.which("gnome-shell"):
        return 0
    said = subprocess.run(["gnome-shell", "--version"], capture_output=True, text=True, timeout=20).stdout
    found = re.search(r"(\d+)", said)
    return int(found[1]) if found else 0


class Shell:
    """with Shell(monitors=[…]) as shell: shell.env … Nothing of it outlives the block."""

    def __init__(self, **options):
        self.options = options

    def __enter__(self):
        self._process = subprocess.Popen([PYTHON, "-I", "-B", SHELL, json.dumps(self.options)], stdin=subprocess.PIPE,
                                         stdout=subprocess.PIPE)
        line = self._process.stdout.readline()
        if not line:
            self._process.wait(30)
            raise AssertionError("the private shell did not start")
        said = json.loads(line)
        self.env, self.pids = said["env"], said["pids"]
        return self

    def __exit__(self, *_):
        self._process.stdin.close()
        self._process.wait(30)

    def overview(self, is_open: bool) -> None:
        subprocess.run(["gdbus", "call", "--session", "-d", "org.gnome.Shell", "-o", "/org/gnome/Shell", "-m",
                        "org.freedesktop.DBus.Properties.Set", "org.gnome.Shell", "OverviewActive",
                        f"<{str(is_open).lower()}>"], env=self.env, check=True, capture_output=True, timeout=10)

    def on_bus(self, name: str) -> bool:
        said = subprocess.run(["gdbus", "call", "--session", "-d", "org.freedesktop.DBus", "-o",
                               "/org/freedesktop/DBus", "-m", "org.freedesktop.DBus.NameHasOwner", name],
                              env=self.env, capture_output=True, text=True, timeout=10)
        return said.stdout.startswith("(true")


def agent(env: dict, monkeypatch, pc: str = "mercy", shared: bool = False):
    """A ctx of the agent whose desktop is the private one."""
    async def session_env(extra=None):
        return dict(env)

    async def yes():
        return True
    monkeypatch.setattr(programs, "desktop_env", session_env)
    monkeypatch.setattr(programs, "desktop", yes)
    return local_ctx({"pc": pc, "host": "test", "shared": shared, "state_dir": env["XDG_RUNTIME_DIR"] + "/state"})
