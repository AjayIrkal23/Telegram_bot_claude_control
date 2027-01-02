"""The sound of the end-to-end test of talking: a private desktop with a sound server of its own, and what is heard in
it. `speaker` is the loudspeaker of the PC and `mic` its microphone, which hears the air `room`; `app_mic` is the
browser's microphone, which hears the air `voice`, and `ear` is the browser's loudspeaker. `out` takes a stream whose
device goes. Nothing here reaches the sound server of this PC."""
import array
import math
import random
import subprocess
import threading
import time

from test_screen_world import XVFB, Desktop

SINKS = ["speaker", "room", "voice", "ear", "out"]
MODULES = {name: ["module-null-sink", f"sink_name={name}"] for name in SINKS} | {
    "mic": ["module-remap-source", "master=room.monitor", "source_name=mic",
            "source_properties=device.description=mic"],
    "app_mic": ["module-remap-source", "master=voice.monitor", "source_name=app_mic",
                "source_properties=device.description=app_mic"]}
RATE = 16000


class Desk:
    """The private desktop. It is checked before anything is played or any volume is changed."""

    def __init__(self):
        self.desk = Desktop(x11=XVFB, screen="640x480", sinks=SINKS, env={"GSETTINGS_BACKEND": "keyfile"})
        self.desk.__enter__()
        self.env, self.folder, self._hum = self.desk.env, self.desk.folder, {}
        try:
            server = self.env["PULSE_SERVER"]
            assert server == f"unix:{self.folder}/pulse/native"
            assert f"Server String: {server}" in self.pactl("info").splitlines(), "not the test's own sound server"
            self.plug("mic")
            self.plug("app_mic")
            self.pactl("set-default-sink", "ear")
            self.pactl("set-default-source", "app_mic")
            for sink in SINKS:
                self._breathe(sink)
            time.sleep(2.5)                     # a null sink renders in blocks of 2 s until something plays into it
        except BaseException:
            self.end()
            raise

    def private(self) -> dict:
        """The environment of every program of the world: nothing of it finds the real desktop."""
        keep = ("PULSE_SERVER", "XDG_RUNTIME_DIR", "DBUS_SESSION_BUS_ADDRESS", "DBUS_SYSTEM_BUS_ADDRESS", "DISPLAY",
                "XDG_SESSION_TYPE", "GSETTINGS_BACKEND", "GST_REGISTRY")
        return {name: self.env[name] for name in keep} | {"WAYLAND_DISPLAY": ""}

    def pactl(self, *args: str) -> str:
        return subprocess.run(["pactl", *args], env=self.env, capture_output=True, text=True, check=True,
                              timeout=10).stdout

    def _breathe(self, sink: str) -> None:
        self._hum[sink] = subprocess.Popen(["pacat", "--latency-msec=10", "-d", sink, "/dev/zero"], env=self.env)

    def plug(self, name: str) -> None:
        self.pactl("load-module", *MODULES[name])
        if name in SINKS and name in self._hum:
            self._hum[name].kill()
            self._hum[name].wait()
            self._breathe(name)

    def unplug(self, name: str) -> float:
        """-> when the device was gone"""
        word = f"{'sink' if name in SINKS else 'source'}_name={name}"
        number = next(line.split()[0] for line in self.pactl("list", "short", "modules").splitlines()
                      if word in line.split())
        if name in SINKS:
            self._hum[name].kill()          # else the server would move it to another loudspeaker
            self._hum[name].wait()
        now = time.monotonic()
        self.pactl("unload-module", number)
        return now

    def speaker(self) -> tuple[str, str]:
        """(volume, muted) of the PC's loudspeaker, as the sound server says them."""
        return (self.pactl("get-sink-volume", "speaker").split("/")[1].strip(),
                self.pactl("get-sink-mute", "speaker").split()[-1])

    def defaults(self) -> tuple[str, str]:
        return self.pactl("get-default-sink").strip(), self.pactl("get-default-source").strip()

    def end(self) -> None:
        for one in self._hum.values():
            one.kill()
            one.wait()
        self.desk.__exit__(None, None, None)


class Voice:
    """A sound into a sink, over and over."""

    def __init__(self, env: dict, sink: str, sound: array.array):
        self.process = subprocess.Popen(["pacat", "--latency-msec=20", f"--rate={RATE}", "--channels=1",
                                         "--format=s16le", "-d", sink], env=env, stdin=subprocess.PIPE)
        self._thread = threading.Thread(target=self._feed, args=(sound.tobytes(),), daemon=True)
        self._thread.start()

    def _feed(self, sound: bytes) -> None:
        try:
            while True:
                self.process.stdin.write(sound)
        except (BrokenPipeError, ValueError, OSError):
            pass

    def stop(self) -> None:
        self.process.kill()
        self.process.wait()
        self._thread.join(2)


class Tone(Voice):
    """Pulses of one tone, with pauses of many lengths, so that a delay of seconds cannot be mistaken."""

    def __init__(self, env: dict, sink: str, hertz: int):
        dice, sound = random.Random(hertz), array.array("h")
        while len(sound) < RATE * 90:
            count, fade = RATE // 5, RATE // 100
            sound.extend(int(9000 * min(1, at / fade, (count - at) / fade) * math.sin(2 * math.pi * hertz * at / RATE))
                         for at in range(count))
            sound.extend([0] * int(RATE * dice.choice((0.25, 0.4, 0.55, 0.7))))
        super().__init__(env, sink, sound)


class Tap:
    """What a sink plays, each 10 ms with the time at which it came."""

    def __init__(self, env: dict, sink: str):
        self.process = subprocess.Popen(["parec", "--latency-msec=10", f"--rate={RATE}", "--channels=1",
                                         "--format=s16le", "-d", f"{sink}.monitor"], env=env, stdout=subprocess.PIPE)
        self._sound, self._start = array.array("h"), float("inf")
        self._thread = threading.Thread(target=self._listen, daemon=True)
        self._thread.start()

    def _listen(self) -> None:
        while len(data := self.process.stdout.read(320)) == 320:
            now = time.monotonic()
            self._sound.frombytes(data)
            self._start = min(self._start, now - len(self._sound) / RATE)    # the least delayed piece tells the time

    def heard(self, since: float, until: float) -> array.array:
        """The samples between the two times; silence where there are none."""
        first, count = round((since - self._start) * RATE), round((until - since) * RATE)
        found = self._sound[max(0, first):max(0, first + count)]
        return array.array("h", [0] * min(count, max(0, -first))) + found + array.array(
            "h", [0] * max(0, count - len(found) - max(0, -first)))

    def end(self) -> None:
        self.process.kill()
        self.process.wait()
        self._thread.join(2)
