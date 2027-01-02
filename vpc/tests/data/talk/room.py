"""A private room for the tests of the talk: /usr/bin/python3 -I -B room.py <scene> [<options as JSON>]

A sound server of its own with a loudspeaker (`speaker`), the air of the room (`room`), the microphone in it (`mic`)
and one more device (`out`), to which the server moves a stream whose device goes. Nothing here may reach the sound
server of the PC: the check comes before the first sound. Prints what the scene measured as one line of JSON."""
import array
import json
import os
import shutil
import signal
import subprocess
import sys
import tempfile
import time

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.dirname(os.path.dirname(os.path.dirname(
    os.path.abspath(__file__)))))))

from vpc.tests.data.screen import desk  # noqa: E402

DEVICES = {"speaker", "room", "out"}
MODULES = ("module-null-sink sink_name=speaker", "module-null-sink sink_name=room", "module-null-sink sink_name=out",
           "module-remap-source master=room.monitor source_name=mic", "set-default-sink out",
           "set-default-source out.monitor")
Gst = GLib = None                           # loaded once the environment names the private server only


def pactl(*args: str) -> str:
    return subprocess.run(["pactl", *args], capture_output=True, text=True, check=True, timeout=10).stdout


def private(folder: str) -> None:
    """Ends the helper before anything is played when the sound server is not the one that it started."""
    said = pactl("info").splitlines()
    server = next((line.split(": ", 1)[1] for line in said if line.startswith("Server String")), "")
    sinks = {line.split("\t")[1] for line in pactl("list", "short", "sinks").splitlines()}
    if server != f"unix:{folder}/pulse/native" or sinks != DEVICES:
        raise SystemExit(f"not the test's own sound server ({server}): nothing is played")


def start(folder: str) -> None:
    global Gst, GLib
    nobody = f"unix:path={folder}/no-bus"
    env = {"HOME": folder, "XDG_RUNTIME_DIR": folder, "XDG_CONFIG_HOME": f"{folder}/config", "PATH": "/usr/bin:/bin",
           "LANG": "C.UTF-8", "PULSE_SERVER": f"unix:{folder}/pulse/native",
           "PULSE_CLIENTCONFIG": f"{folder}/client.conf", "GST_REGISTRY": f"{desk.TOOLS}/gstreamer-registry.bin",
           "DBUS_SESSION_BUS_ADDRESS": nobody, "DBUS_SYSTEM_BUS_ADDRESS": nobody}
    os.environ.clear()
    os.environ.update(env)
    os.mkdir(f"{folder}/pulse", 0o700)
    with open(f"{folder}/client.conf", "w") as file:
        file.write("autospawn = no\n")
    with open(f"{folder}/pulse.pa", "w") as file:
        for line in MODULES:
            file.write(f"load-module {line}\n" if line.startswith("module") else f"{line}\n")
        file.write(f"load-module module-native-protocol-unix socket={folder}/pulse/native auth-anonymous=1\n")
    desk.start("pulse", ["pulseaudio", "-n", "-F", f"{folder}/pulse.pa", "--daemonize=no", "--exit-idle-time=-1",
                         "--use-pid-file=false", "--disable-shm=true"], env, folder)
    desk.wait_for(lambda: os.path.exists(f"{folder}/pulse/native"), "the sound server")
    private(folder)
    # A null sink that nobody plays into renders in blocks of 2 s, and a recording of it, or of the microphone behind
    # it, starts that much later. Real devices do not do that: here each sink plays silence and each source is heard.
    for sink in DEVICES:
        desk.start(f"hum-{sink}", ["pacat", "--latency-msec=10", "-d", sink, "/dev/zero"], env, folder)
    for source in ("mic", "speaker.monitor"):
        desk.start(f"tap-{source}", ["parec", "--latency-msec=10", "-d", source, "/dev/null"], env, folder)
    time.sleep(2.5)                                     # the blocks of 2 s that were rendered already run out
    import gi
    gi.require_version("Gst", "1.0")
    from gi.repository import GLib as glib, Gst as gst
    Gst, GLib = gst, glib
    Gst.init(None)


def run(seconds: float, tick=None) -> None:
    """The main loop for this long, with tick() between its turns."""
    context, end = GLib.MainContext.default(), time.monotonic() + seconds
    while time.monotonic() < end:
        if tick:
            tick()
        context.iteration(False)
        time.sleep(0.002)


def pipeline(text: str, device: str | None = None):
    pipe = Gst.parse_launch(text)
    if device:
        pipe.get_by_name("device").set_property("device", device)
    return pipe


def pulled(text: str, pieces: list[bytes]) -> list[bytes]:
    """`pieces` through a pipeline from appsrc `in` to appsink `out`, as fast as it goes."""
    pipe = pipeline(text)
    pipe.set_state(Gst.State.PLAYING)
    for at, one in enumerate(pieces):
        buffer = Gst.Buffer.new_wrapped(one)
        buffer.pts, buffer.duration = at * 20_000_000, 20_000_000
        pipe.get_by_name("in").emit("push-buffer", buffer)
    pipe.get_by_name("in").emit("end-of-stream")
    out, found = pipe.get_by_name("out"), []
    while sample := out.emit("pull-sample"):
        found.append(sample.get_buffer().extract_dup(0, sample.get_buffer().get_size()))
    pipe.set_state(Gst.State.NULL)
    return found


def encode(samples: array.array) -> list[bytes]:
    """His side: packets of 20 ms as the app sends them."""
    frames = [samples[at:at + 320].tobytes() for at in range(0, len(samples) - 319, 320)]
    return pulled("appsrc name=in format=time caps=audio/x-raw,format=S16LE,layout=interleaved,rate=16000,channels=1 ! "
                  "opusenc audio-type=voice bitrate=24000 ! appsink name=out sync=false", frames)


def decode(packets: list[bytes]) -> list[array.array]:
    """320 samples for each packet."""
    found = pulled("appsrc name=in format=time caps=audio/x-opus,channel-mapping-family=0,rate=48000,channels=1 ! "
                   "opusdec ! audioconvert ! audioresample ! audio/x-raw,format=S16LE,rate=16000,channels=1 ! "
                   "appsink name=out sync=false", packets)
    whole = array.array("h", b"".join(found))
    return [whole[at:at + 320] for at in range(0, len(whole), 320)]


class Ear:
    """What a device hears, each piece with the time at which it came."""

    def __init__(self, device: str):
        self.pieces: list = []
        self.pipe = pipeline("pulsesrc name=device client-name=test-ear buffer-time=40000 latency-time=10000 ! "
                             "audio/x-raw,format=S16LE,rate=16000,channels=1 ! appsink name=out sync=false "
                             "emit-signals=true", device)
        self.pipe.get_by_name("out").connect("new-sample", self._sample)
        self.pipe.set_state(Gst.State.PLAYING)

    def _sample(self, out):
        buffer = out.emit("pull-sample").get_buffer()
        self.pieces.append((time.monotonic(), buffer.extract_dup(0, buffer.get_size())))
        return Gst.FlowReturn.OK

    def between(self, start: float, end: float) -> array.array:
        return array.array("h", b"".join(data for at, data in list(self.pieces) if start <= at < end))


def voice(folder: str, samples: array.array, device: str):
    """A voice in the room (or a sound on another device). -> the call that starts it."""
    name = f"{folder}/{device}.raw"
    with open(name, "wb") as file:
        file.write(samples.tobytes())
    argv = ["pacat", "--latency-msec=10", "--rate=16000", "--channels=1", "--format=s16le", "-d", device, name]
    return lambda: desk.start(f"voice-{device}", argv, dict(os.environ), folder)


def echo_path(gain: float):
    """What the loudspeaker plays reaches the microphone 23 ms later and this much weaker."""
    pipe = pipeline("pulsesrc device=speaker.monitor client-name=test-echo buffer-time=20000 latency-time=5000 ! "
                    "audio/x-raw,format=S16LE,rate=16000,channels=1 ! queue max-size-time=0 max-size-bytes=0 "
                    f"max-size-buffers=0 min-threshold-time=23000000 ! volume volume={gain} ! "
                    "pulsesink device=room client-name=test-echo buffer-time=40000 latency-time=10000 sync=false")
    pipe.set_state(Gst.State.PLAYING)
    return pipe


def main() -> None:
    folder = tempfile.mkdtemp(prefix="vpct")            # short: a socket path holds 107 bytes
    signal.signal(signal.SIGTERM, lambda *_: sys.exit(1))
    try:
        start(folder)
        from vpc.tests.data.talk import room_scenes
        options = json.loads(sys.argv[2]) if len(sys.argv) > 2 else {}
        print(json.dumps(getattr(room_scenes, sys.argv[1])(folder, **options)), flush=True)
    finally:
        for one in desk.running.values():
            one.kill()
            one.wait()
        shutil.rmtree(folder, ignore_errors=True)


if __name__ == "__main__":
    sys.modules["vpc.tests.data.talk.room"] = sys.modules["__main__"]      # one copy for the scenes
    main()
    sys.stdout.flush()
    os._exit(0)                                         # without waiting for the threads of GStreamer
