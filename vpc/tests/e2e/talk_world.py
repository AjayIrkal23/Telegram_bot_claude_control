"""The world of the end-to-end test of talking: the whole virtual PC of `stack.py` on a private desktop with a sound
server of its own, the web app built into a folder of the test, and browsers that come in through the front. No tests
in here."""
import json
import os
import shutil
import subprocess
import sys
import tempfile
import time
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent))

from stack import PCS, PIN, PC, Stack  # noqa: E402
from talk_measure import delay, envelope, loudest  # noqa: E402
from talk_sound import Desk, Tap, Tone  # noqa: E402
from test_screen_world import until  # noqa: E402
from test_talk_world import Recordings, Services  # noqa: E402

WEB = HERE.parents[1] / "web"
OPEN = "You and the room can hear each other."
# way: (where it is said, where it is heard, Hz)
WAYS = {"to the room": ("voice", "speaker", 880), "from the room": ("room", "ear", 1320)}


class TalkPC(PC):
    """The PC with the sound: its agent lives on the private desktop, and only here a virtual device counts as real."""

    def write(self) -> None:
        super().write()
        config = json.loads((self.dir / "agent.json").read_text())
        config["env"] |= self.stack.private      # above the real desktop's, which `desktop_env` would read
        self._json("agent.json", config)

    def start_agent(self) -> None:
        self.stack.run(f"{self.name}-agent", [sys.executable, "-B", str(HERE / "talk_agent.py")],
                       VPC_AGENT_CONFIG=str(self.dir / "agent.json"), TMUX_TMPDIR=str(self.dir / "tmux"),
                       VPC_FAKE_SCREEN=str(self.dir / "screen.jsonl"))
        self.stack.wait(lambda: self.chat("page")["up"], f"vpc-agent with the door of {self.name}")


class TalkStack(Stack):
    def __init__(self, private: dict, web: Path):
        super().__init__(web=web)
        self.private = private
        self.pcs[PCS[0]["name"]] = TalkPC(self, PCS[0])

    def run(self, name: str, argv: list[str], **env: str) -> None:
        super().run(name, argv, **(self.private | env))     # no program of the world finds the real desktop


class Browser:
    """One browser with one page, driven through `vpc/web/scripts/talk.mjs`."""

    def __init__(self, world: "World", mic: bool = True, direct: bool = True):
        how = {"port": world.stack.port, "hosts": [pc.host for pc in world.stack.pcs.values()], "mic": mic,
               "direct": direct}
        temporary = world.built / "tmp"         # the browser's profile: it goes with the world, also when killed
        temporary.mkdir(exist_ok=True)
        self.process = subprocess.Popen(["node", "scripts/talk.mjs", json.dumps(how)], cwd=WEB, text=True,
                                        env={**os.environ, **world.sound.private(), "TMPDIR": str(temporary)},
                                        stdin=subprocess.PIPE, stdout=subprocess.PIPE)
        self._answer()                          # it is ready

    def _answer(self) -> dict:
        line = self.process.stdout.readline()
        assert line, f"the browser's driver ended ({self.process.wait(5)})"
        return json.loads(line)

    def do(self, what: str, **more):
        self.process.stdin.write(json.dumps({"do": what, **more}) + "\n")
        self.process.stdin.flush()
        answer = self._answer()
        if "error" in answer:
            raise AssertionError(f"{what} {more}: {answer['error']}\n--- page\n{self._text()}")
        return answer["value"]

    def _text(self) -> str:
        self.process.stdin.write('{"do": "text"}\n')
        self.process.stdin.flush()
        return str(self._answer())[-1500:]

    def click(self, name: str, seconds: float = 8, **how) -> None:
        self.do("click", name=name, timeout=seconds * 1000, **how)

    def wait(self, text: str, seconds: float = 8) -> None:
        self.do("wait", text=text, timeout=seconds * 1000)

    def text(self) -> str:
        return self.do("text")

    def end(self) -> None:
        if self.process.poll() is None:
            self.process.stdin.close()          # it closes its browser and ends
            try:
                self.process.wait(20)
            except subprocess.TimeoutExpired:
                self.process.kill()
                self.process.wait()


def build_page(out: Path, root: Path = WEB) -> None:
    """The page of a stand, into a folder of its own, and past Vite's one build at a time for each project."""
    subprocess.run([str(WEB / "node_modules/.bin/vite"), "build", "--bypass-lock", "--outDir", str(out), "--emptyOutDir",
                    "--logLevel", "warn"], cwd=root, check=True, timeout=300)


class World:
    def __init__(self):
        self.browsers: list[Browser] = []
        self.built = self.stack = self.services = self.recordings = None
        self.sound = Desk()
        try:
            self.built = Path(tempfile.mkdtemp(prefix="vpce"))
            build_page(self.built / "web")
            self.services = Services(self.sound)
            self.stack = TalkStack(self.sound.private(), self.built / "web")
            self.stack.__enter__()
            self.recordings = Recordings(self.sound.env["PULSE_SERVER"])
        except BaseException:
            self.stop()
            raise
        self.pc = self.stack.pcs[PCS[0]["name"]]

    def browser(self, **how) -> Browser:
        self.browsers.append(Browser(self, **how))
        return self.browsers[-1]

    # ---- what a person does

    def enter(self, browser: Browser) -> Browser:
        """Connects it with a code, unlocks with the PIN and opens the page of the PC."""
        browser.do("goto", url=f"https://{self.pc.host}/")
        browser.do("fill", label="Pairing code", value=self.pc.admin("pair")["code"])
        browser.click("Connect")
        browser.click(f"Unlock {self.pc.name}")
        self.type_pin(browser)
        self.overview(browser)
        return browser

    def overview(self, browser: Browser) -> None:
        """The app opened anew on the page of the PC. The blank page first: a reload would open the page he left."""
        browser.do("goto", url="about:blank")
        browser.do("goto", url=f"https://{self.pc.host}/?pc={self.pc.name}&view=overview")
        browser.wait("Talk")

    def type_pin(self, browser: Browser) -> None:
        """Into the sheet that asks for it."""
        browser.wait(f"The PIN of {self.pc.name}")
        browser.do("type", text=PIN)
        until(lambda: f"Unlock {self.pc.name}" not in browser.text(), 10, "the unlock")

    def talk(self, browser: Browser) -> float:
        """The tap on "Talk", until both hear each other. -> the seconds that took"""
        name = "Talk again" if "Talk again" in browser.text() else "Talk"
        at = time.monotonic()
        browser.click(name)
        browser.wait(OPEN, 10)
        took = time.monotonic() - at
        until(lambda: self.recordings.now() == 1, 3, "the recording")
        return took

    def hang_up(self, browser: Browser) -> None:
        browser.click("End")
        browser.wait("The conversation is over.")
        until(lambda: not self.recordings.now(), 4, "the end of the recording")

    def closed(self, what: str, since: float, within: float = 4.0) -> None:
        """The microphone of the PC, read from the sound server."""
        until(lambda: not self.recordings.now(), within + 4, f"the end of the recording after: {what}")
        took = self.recordings.changes[-1][0] - since
        print(f"MEASURED microphone closed {took:.2f} s after: {what}")
        assert took >= 0, f"the recording had ended before: {what}"
        assert took <= within, f"the microphone was open {took:.2f} s after: {what}"

    # ---- what is left

    def running(self) -> list[int]:
        """Every process that lives on the private desktop: each was given its runtime folder."""
        mark, found = f"XDG_RUNTIME_DIR={self.sound.folder}".encode(), []
        for proc in Path("/proc").iterdir():
            try:
                if proc.name.isdigit() and mark in (proc / "environ").read_bytes().split(b"\0"):
                    found.append(int(proc.name))
            except OSError:
                pass
        return found

    def stop(self) -> None:
        for one in self.browsers:
            one.end()
        if self.recordings:
            self.recordings.close()
        if self.stack:
            self.stack.stop()
        if self.services:
            self.services.log.end()
        if self.built:
            shutil.rmtree(self.built, ignore_errors=True)
        self.sound.end()
        self.recordings = self.stack = self.services = self.built = None


class Talkers:
    """Both sides talk in pulses, 880 Hz into the browser's microphone and 1,320 Hz into the room, and what every
    place hears is kept."""

    def __init__(self, sound: Desk, ways=tuple(WAYS)):
        self.tones = [Tone(sound.env, WAYS[way][0], WAYS[way][2]) for way in ways]
        self.taps = {name: Tap(sound.env, name) for name in ("voice", "speaker", "room", "ear")}

    def measure(self, way: str, seconds: float = 10, most: float = 3.0) -> tuple[float, float, float]:
        """(delay, share of the heard that was said that much before, dB above the neighbours), of the last
        `seconds`."""
        said, heard, hertz = WAYS[way]
        now = time.monotonic() - 0.2
        start = now - seconds - most
        found = delay(envelope(self.taps[said].heard(start, now - most), hertz),
                      envelope(self.taps[heard].heard(start, now), hertz), most)
        amplitude, above = loudest(self.taps[heard].heard(now - seconds, now), hertz)
        assert amplitude > 100, f"{way}: nothing of {hertz} Hz is heard ({amplitude:.0f} of 32768)"
        return found[0], found[1], above

    def both_hear(self, what: str, limit: float = 0.3, seconds: float = 10, most: float = 3.0,
                  sure: float = 0.75) -> None:
        """Both tones are found, stand 20 dB above their neighbours and come at most `limit` seconds late. `sure`
        is the share of `delay` from which on the lag counts as found."""
        for way in WAYS:
            late, share, above = self.measure(way, seconds, most)
            print(f"MEASURED {what}, {way}: {late:.2f} s late, {above:.0f} dB above its neighbours (share {share:.2f})")
            assert share >= sure and above >= 20, f"{what}, {way}: the tone is not found ({share:.2f}, {above:.0f} dB)"
            assert late <= limit, f"{what}, {way}: {late:.2f} s late"

    def end(self) -> None:
        for one in self.tones:
            one.stop()
        for one in self.taps.values():
            one.end()
