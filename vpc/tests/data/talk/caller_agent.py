"""The agent and the app in one, for the tests of the talk child (SPEC talk 5.6): starts the real child and speaks with
it over its pipes in frames `[u32 length][u8 type][payload]`. Imported by `test_talk_world.py`."""
import json
import signal
import struct
import subprocess
import threading
import time
from pathlib import Path

from test_screen_world import PYTHON, until

from vpc.talk.wire import Newer

CHILD = Path(__file__).parents[3] / "talk" / "main.py"
CONFIG = {"pc": "girni", "name": "Ajay", "mic": "mic", "speaker": "speaker", "rtc": False, "muted": False}


class Child:
    """It answers the child's wish for a tone and gives a sign of life twice a second, with what has come of the room,
    as the app does."""

    def __init__(self, env: dict, patch: str | None = None, alive=True, answers=True, **config):
        self.said, self.reports, self.voice = [], [], []        # each JSON with "at"
        self.alive, self.answers = alive, answers
        self.newer, self._turn = Newer(), threading.Lock()
        program = [str(CHILD)] if patch is None else ["-c", "\n".join(
            ["import sys", f"sys.path.insert(0, {str(CHILD.parents[2])!r})", "from vpc.talk import main", patch,
             "main.main()"])]
        self.errors = Path(env["XDG_RUNTIME_DIR"], "talk.err")
        with open(self.errors, "wb") as errors:
            self.process = subprocess.Popen([PYTHON, "-I", "-B", *program], env=env, stdin=subprocess.PIPE,
                                            stdout=subprocess.PIPE, stderr=errors, start_new_session=True)
        self.write(0, CONFIG | config)
        threading.Thread(target=self._read, daemon=True).start()
        threading.Thread(target=self._breathe, daemon=True).start()

    def write(self, kind: int, what) -> float:
        data = what if isinstance(what, bytes) else json.dumps(what).encode()
        now = time.monotonic()
        with self._turn:
            try:
                self.process.stdin.write(struct.pack(">IB", len(data), kind) + data)
                self.process.stdin.flush()
            except (BrokenPipeError, ValueError):
                pass
        return now

    def app(self, t: str, **fields) -> float:
        """-> when it was sent"""
        return self.write(0, {"t": t, **fields})

    def agent(self, t: str, **fields) -> float:
        return self.write(3, {"t": t, **fields})

    def _read(self):
        out = self.process.stdout
        while len(head := out.read(5)) == 5:
            size, kind = struct.unpack(">IB", head)
            data, now = out.read(size), time.monotonic()
            if kind == 2:
                self.newer.take(data, "relay")
                self.voice.append((now, data))
                continue
            message = json.loads(data) | {"at": now}
            {0: self.said, 3: self.reports}[kind].append(message)
            if kind == 3 and message["t"] == "tone" and self.answers:
                self.agent("tone")

    def _breathe(self):
        while self.process.poll() is None:
            if self.alive:
                self.app("heard", **self.newer.heard())
            time.sleep(0.5)

    def of(self, t: str) -> list[dict]:
        return [one for one in self.said if one["t"] == t]

    def tones(self) -> list[dict]:
        return [one for one in self.reports if one["t"] == "tone"]

    def muted(self) -> list[bool]:
        return [one["on"] for one in self.reports if one["t"] == "muted"]

    def state(self) -> dict:
        return (self.of("state") or [{}])[-1]

    def until_state(self, seconds: float = 10, **fits) -> dict:
        try:
            until(lambda: all(self.state().get(name) == value for name, value in fits.items()), seconds)
        except AssertionError:
            raise AssertionError(f"state {fits} never came; the last: {self.state()}, {self.of('closed')}") from None
        return self.state()

    def closed(self, seconds: float = 8) -> str:
        """The reason; the child then ends by itself."""
        reason = until(lambda: self.of("closed"), seconds, "closed")[0]["reason"]
        assert self.process.wait(3) == 0
        return reason

    def end(self) -> None:
        if self.process.poll() is None:
            self.process.send_signal(signal.SIGTERM)
        try:
            self.process.wait(2)
        finally:
            if self.process.poll() is None:
                self.process.kill()
                self.process.wait()
