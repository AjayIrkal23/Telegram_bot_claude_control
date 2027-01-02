"""The world of the talk child's tests (SPEC talk 5.4 to 5.6): a private X server and a private sound server with a
loudspeaker, the air of a room and a microphone in it, and stand-ins for the desktop's services. The real child is
started and spoken to by `data/talk/caller_agent.py`. What the microphone does is read from the sound server, never from
the child. No tests in here; the sound server and the desktop of the PC are never touched."""
import array
import json
import subprocess
import threading
import time
from pathlib import Path

import pulsectl
import pytest
from data.talk.caller_agent import CHILD, Child  # noqa: F401
from test_screen_world import PYTHON, XVFB, Desktop, needs, until

CALLER = Path(__file__).parent / "data" / "talk" / "caller.py"
NEEDS = needs(XVFB, PYTHON, "dbus-daemon", "pulseaudio", "pactl", "parec")
SINKS = ["speaker", "room", "out"]                  # `out`: where the server would move a stream whose device goes
OURS = "docketrun-assist"
NO_STUN = "from vpc.screen import rtc\nrtc.number_of = lambda name: None"      # no look-up on a real network


class Recordings:
    """How many recordings the child has in the list of the sound server, looked at every 20 ms."""

    def __init__(self, server: str):
        self.changes = [(time.monotonic(), 0)]
        self._pulse = pulsectl.Pulse("test-recordings", server=server)
        self._over = threading.Event()
        self._thread = threading.Thread(target=self._watch, daemon=True)
        self._thread.start()

    def _watch(self):
        while not self._over.wait(0.02):
            count = sum(one.proplist.get("application.name") == OURS for one in self._pulse.source_output_list())
            if count != self.changes[-1][1]:
                self.changes.append((time.monotonic(), count))

    def now(self) -> int:
        return self.changes[-1][1]

    def seen(self, since: float) -> bool:
        """Whether there was a recording at any time from `since` on."""
        then = [count for at, count in self.changes if at < since][-1:]
        return any(then) or any(count for at, count in self.changes if at >= since)

    def first(self, since: float) -> float:
        return next(at for at, count in self.changes if at >= since and count)

    def ended(self, since: float, within: float = 1.0) -> None:
        until(lambda: not self.now(), within + 1, "the end of the recording")
        assert self.changes[-1][0] - since <= within, f"the microphone was open {self.changes[-1][0] - since:.2f} s on"

    def close(self):
        self._over.set()
        self._thread.join(2)
        self._pulse.close()


class Ear:
    """What the loudspeaker plays: the time of each 10 ms that is loud."""

    def __init__(self, env: dict):
        self.loud: list[float] = []
        self.process = subprocess.Popen(["parec", "--latency-msec=10", "--rate=16000", "--channels=1",
                                         "--format=s16le", "-d", "speaker.monitor"], env=env, stdout=subprocess.PIPE)
        threading.Thread(target=self._listen, daemon=True).start()

    def _listen(self):
        while len(data := self.process.stdout.read(320)) == 320:
            if max(map(abs, array.array("h", data))) > 1000:
                self.loud.append(time.monotonic())

    def since(self, when: float) -> list[float]:
        return [at for at in self.loud if at >= when]


class Room:
    def __init__(self, desk: Desktop):
        self.desk, self.env, self._packets = desk, desk.env, []
        server = self.env["PULSE_SERVER"]
        assert f"Server String: {server}" in self.pactl("info").splitlines(), "not the test's own sound server"
        self.microphone()
        self.pactl("set-default-sink", "out")
        self.pactl("set-default-source", "out.monitor")
        # A null sink that nobody plays into renders in blocks of 2 s, and a recording behind it starts that much later.
        self._hum = [subprocess.Popen(["pacat", "--latency-msec=10", "-d", sink, "/dev/zero"], env=self.env)
                     for sink in SINKS]
        self.ear, self.recordings = Ear(self.env), Recordings(server)
        time.sleep(2.5)

    def pactl(self, *args: str) -> str:
        return subprocess.run(["pactl", *args], env=self.env, capture_output=True, text=True, check=True,
                              timeout=10).stdout

    def microphone(self) -> None:
        self._mic = self.pactl("load-module", "module-remap-source", "master=room.monitor", "source_name=mic").strip()

    def unplug(self) -> None:
        self.pactl("unload-module", self._mic)

    def hide(self, on: bool) -> None:
        """`show-in-lock-screen`, in the keyfile that the child reads when it starts."""
        file = Path(self.env["XDG_CONFIG_HOME"], "glib-2.0", "settings", "keyfile")
        file.parent.mkdir(parents=True, exist_ok=True)
        file.write_text(f"[org/gnome/desktop/notifications]\nshow-in-lock-screen={'false' if on else 'true'}\n")

    def packets(self) -> list[bytes]:
        """His voice: 100 Opus packets."""
        if not self._packets:
            done = subprocess.run([PYTHON, "-I", "-B", str(CALLER), "--packets", "100"], env=self.env,
                                  capture_output=True, text=True, check=True, timeout=30)
            self._packets = [bytes.fromhex(line) for line in done.stdout.split()]
        return self._packets

    def end(self) -> None:
        self.recordings.close()
        for one in [*self._hum, self.ear.process]:
            one.kill()
            one.wait()


class Services:
    """The desktop's services, with the orders of `data/screen/services.py`."""

    def __init__(self, room: Room, *names: str):
        # one desk for many tests: the `ready` of the stand-in before must not count for the new one
        Path(room.desk.folder, "services.log").unlink(missing_ok=True)
        self.room, self.log = room, room.desk.services(*(names or ("notes", "session", "saver", "shell", "orders")))

    def order(self, do: str, **more) -> float:
        now = time.monotonic()
        words = json.dumps(json.dumps({"do": do, **more}))      # GVariant reads a string quoted as JSON writes it
        subprocess.run(["gdbus", "call", "--session", "-d", "test.Orders", "-o", "/test/Orders", "-m",
                        "test.Orders.Do", words], env=self.room.env, check=True, capture_output=True, timeout=10)
        return now

    def calls(self, name: str) -> list[dict]:
        return self.log.lines(call=name)

    def taken_away(self) -> bool:
        """Whether the last notice is the one that was closed: each change of words closes the one before."""
        closed = self.calls("CloseNotification")
        return bool(closed) and closed[-1]["args"][0] == self.notices()[-1]["id"]

    def notices(self) -> list[dict]:
        return self.calls("Notify")

    def body(self) -> str:
        return self.notices()[-1]["args"][4]

    def actions(self) -> list[str]:
        return self.notices()[-1]["args"][5]

    def press(self, action: str) -> float:
        return self.order("press", id=self.notices()[-1]["id"], action=action)


def opened(one: Child, room: Room) -> None:
    """The line is open, and the sound server has the recording."""
    one.until_state(10, phase="open", room="on")
    until(lambda: room.recordings.now() == 1, what="the recording")


@pytest.fixture(scope="module")
def room():
    with Desktop(x11=XVFB, screen="640x480", sinks=SINKS, env={"GSETTINGS_BACKEND": "keyfile"}) as desk:
        found = Room(desk)
        yield found
        found.end()


@pytest.fixture
def services(room):
    found = Services(room)
    yield found
    found.log.end()


@pytest.fixture
def child(room):
    made = []

    def start(**how) -> Child:
        made.append(Child(room.env, **how))
        return made[-1]
    room.hide(False)
    yield start
    for one in made:
        one.end()
        print(one.errors.read_text()[-3000:])           # shown when the test fails
    until(lambda: not room.recordings.now(), 3, "the end of every recording")
