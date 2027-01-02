"""The world of the screen's tests: a private desktop, a window in it that writes down what reaches it, and a viewer who
speaks with the real child as the agent does. No tests in here. Whatever needs `gi` runs under /usr/bin/python3."""
import json
import os
import shutil
import signal
import struct
import subprocess
import threading
import time
from pathlib import Path

import pytest

DATA = Path(__file__).parent / "data" / "screen"
CHILD = Path(__file__).parents[1] / "screen" / "main.py"
PYTHON = "/usr/bin/python3"
XVFB = os.environ.get("VPC_XVFB") or shutil.which("Xvfb")
H264, ALL = ["avc1.42C028", "avc1.640028"], ["avc1.42C028", "avc1.640028", "vp8", "jpeg"]


TOOLS = os.environ.get("VPC_TOOLS") or os.path.expanduser("~/.cache/vpc-tools")     # unpacked, not installed


def found(name) -> bool:
    return bool(name and (shutil.which(name) or shutil.which(name, path=f"{TOOLS}/usr/bin")))


def needs(*programs):
    """Skips where a program is missing. On mercy all of them are there, so there a skip is a failure."""
    missing = [name for name in programs if not found(name)]
    return pytest.mark.skipif(bool(missing), reason=f"not here: {missing}")


def until(fits, seconds: float = 8, what: str = "it"):
    end = time.monotonic() + seconds
    while not (found := fits()):
        if time.monotonic() > end:
            raise AssertionError(f"{what} never came")
        time.sleep(0.005)
    return found


def awake(viewer, window):
    """A private GNOME has a keyboard and a mouse only while a viewer brings his. A window on a busy PC meets them late,
    and what was pressed before that is lost."""
    before = len(window.lines(ev="key"))
    until(lambda: (viewer.send("tap", code="Pause"), time.sleep(0.3), window.lines(ev="key")[before:])[-1],
          what="the first key")


class Log:
    """A program of the test that writes lines of JSON into a file."""

    def __init__(self, folder, env, name: str, *args):
        self.file = Path(folder, f"{name}.log")
        self.process = subprocess.Popen([PYTHON, str(DATA / f"{name}.py"), str(self.file), *args], env=env,
                                        stderr=subprocess.DEVNULL)

    def lines(self, **fits) -> list[dict]:
        text = self.file.read_text() if self.file.exists() else ""
        found = [json.loads(line) for line in text.splitlines() if line.endswith("}")]
        return [one for one in found if all(one.get(name) == value for name, value in fits.items())]

    def signal(self, number):
        self.process.send_signal(number)

    def end(self):
        self.process.kill()
        self.process.wait()


class Desktop:
    """with Desktop(monitors=[…]) as desk: … Nothing of it outlives the block, whatever happens in it."""

    def __init__(self, **options):
        self.options, self._programs = options, []

    def __enter__(self):
        self._process = subprocess.Popen([PYTHON, "-I", str(DATA / "desk.py"), json.dumps(self.options)],
                                         stdin=subprocess.PIPE, stdout=subprocess.PIPE)
        line = self._process.stdout.readline()
        assert line, "the private desktop did not start"
        found = json.loads(line)
        self.env, self.pids = found["env"], found["pids"]
        self.folder = self.env["XDG_RUNTIME_DIR"]
        return self

    def __exit__(self, *_):
        for one in self._programs:
            one.end()
        self._process.stdin.close()
        self._process.wait(15)

    def window(self) -> Log:
        log = self._add(Log(self.folder, self.env, "window"))
        until(lambda: log.lines(ev="ready"), 15, "the window")
        return log

    def services(self, *names) -> Log:
        log = self._add(Log(self.folder, self.env, "services", *names))
        until(lambda: log.lines(call="ready"), 10, "the services")
        return log

    def laptop(self) -> Log:
        log = self._add(Log(self.folder, self.env, "laptop"))
        until(lambda: log.lines(ev="ready"), 10, "the laptop")
        return log

    def _add(self, one):
        self._programs.append(one)
        return one

    def viewer(self, patch: str | None = None, **config) -> "Viewer":
        """patch: Python that changes the child before it starts, for what no real desktop does on demand."""
        return self._add(Viewer(self.env, config, patch=patch))

    def call(self, name, path, method, *args) -> str:
        return subprocess.run(["gdbus", "call", "--session", "-d", name, "-o", path, "-m", method, *args], env=self.env,
                              capture_output=True, text=True, timeout=10).stdout


class Viewer:
    """The agent and the app in one: starts the child, keeps what it says, acknowledges pictures after `late`
    seconds."""

    def __init__(self, env: dict, config: dict, ack=True, late=0.0, patch: str | None = None):
        self.config = {"backend": "x11" if env["XDG_SESSION_TYPE"] == "x11" else "mutter", "monitor": "Meta-0",
                       "codecs": ALL, "maxw": 1280, "fps": 30, "kbit": 4000, "audio": False, "view_only": False,
                       "notice": False, "hold": False, "rtc": False, "captured": False} | config
        self.ack, self.late = ack, late
        self.said, self.reports, self.pictures, self.sound = [], [], [], []      # each with "at"
        self.errors = open(Path(env["XDG_RUNTIME_DIR"], "child.err"), "ab")
        program = [str(CHILD)] if patch is None else ["-c", "\n".join(
            ["import sys", f"sys.path.insert(0, {str(CHILD.parents[2])!r})", "from vpc.screen import main", patch,
             "main.main()"])]
        self.process = subprocess.Popen([PYTHON, "-I", "-B", *program], env=env, stdin=subprocess.PIPE,
                                        stdout=subprocess.PIPE, stderr=self.errors, start_new_session=True)
        self._turn = threading.Lock()
        self.began = time.monotonic()
        self._write(self.config)
        threading.Thread(target=self._read, daemon=True).start()

    def _write(self, message):
        with self._turn:
            try:
                self.process.stdin.write(json.dumps(message).encode() + b"\n")
                self.process.stdin.flush()
            except (BrokenPipeError, ValueError):
                pass

    def send(self, t, **fields) -> float:
        """-> when it was sent"""
        now = time.monotonic()
        self._write({"t": t, **fields})
        return now

    def _read(self):
        out = self.process.stdout
        while len(head := out.read(5)) == 5:
            size, kind = struct.unpack(">IB", head)
            data, now = out.read(size), time.monotonic()
            if kind in (0, 3):
                (self.said if kind == 0 else self.reports).append(json.loads(data) | {"at": now})
                continue
            head = dict(zip(("kind", "key", "none", "seq", "ms"), struct.unpack("<BBHII", data[:12])))
            (self.pictures if kind == 1 else self.sound).append(head | {"data": data[12:], "at": now})
            if kind == 1 and self.ack:
                if self.late:
                    threading.Timer(self.late, self.send, ["ack"], {"seq": head["seq"]}).start()
                else:
                    self.send("ack", seq=head["seq"])

    def of(self, t, **fits) -> list[dict]:
        return [one for one in self.said if one["t"] == t and all(one.get(k) == v for k, v in fits.items())]

    def wait(self, t, seconds=8, **fits) -> dict:
        return until(lambda: self.of(t, **fits), seconds, f"{t} {fits}")[0]

    def picture(self, count=1, seconds=10):
        return until(lambda: self.pictures[count - 1:], seconds, f"picture {count}")[0]

    def seen(self, *places) -> list[dict]:
        """What each picture since the last key frame shows at those places (x, y from 0 to 1)."""
        pictures = list(self.pictures)
        first = max(at for at, one in enumerate(pictures) if one["key"])
        given = b"".join(struct.pack(">I", len(one["data"])) + one["data"] for one in pictures[first:])
        numbers = [str(number) for place in places for number in place]
        out = subprocess.run([PYTHON, str(DATA / "decode.py"), self.of("video")[-1]["codec"], *numbers], input=given,
                             capture_output=True, timeout=60).stdout
        return [one | {"at": picture["at"]} for one, picture in zip(json.loads(out), pictures[first:]) if one]

    def end(self, seconds=2.0) -> int:
        """As the agent ends it. -> its exit code; it must not need the SIGKILL."""
        if self.process.poll() is None:
            self.process.send_signal(signal.SIGTERM)
        try:
            return self.process.wait(seconds)
        finally:
            if self.process.poll() is None:
                os.killpg(self.process.pid, signal.SIGKILL)
                self.process.wait()
            self.errors.close()


def left() -> list[str]:
    """What of the tests still runs."""
    found = subprocess.run(["pgrep", "-af", "gnome-shell --headless|[X]vfb -displayfd|screen/main.py|data/screen/"],
                           capture_output=True, text=True).stdout
    return [line for line in found.splitlines() if "pgrep" not in line]
