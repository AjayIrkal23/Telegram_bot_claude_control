"""A private desktop for the tests: /usr/bin/python3 -I desk.py '{"monitors": ["1920x1080"]}'

Own D-Bus, home and runtime folder; gnome-shell runs headless with virtual monitors and never sees the real session.
Prints {"env": {...}, "pids": {...}} when it is there and lives until its standard input ends, so nothing of it survives
the test that started it, also when that is killed.

{"x11": "/path/Xvfb"} gives an X server without a window manager instead. {"sinks": [name, …]} adds silent sound
outputs: through pipewire-pulse where the PC has it, else through a PulseAudio of its own; {"mic": true} adds a
microphone that is not one."""
import ctypes
import json
import os
import shutil
import signal
import subprocess
import sys
import tempfile
import time

BUS = """<!DOCTYPE busconfig PUBLIC "-//freedesktop//DTD D-Bus Bus Configuration 1.0//EN"
 "http://www.freedesktop.org/standards/dbus/1.0/busconfig.dtd">
<busconfig><type>session</type><listen>unix:path={0}/bus</listen>
<policy context="default"><allow send_destination="*" eavesdrop="true"/><allow eavesdrop="true"/><allow own="*"/>
</policy>
</busconfig>"""
SINK = """context.objects = [ {{ factory = adapter args = {{ factory.name = support.null-audio-sink
 node.name = {0} media.class = {1} object.linger = true audio.position = [ FL FR ] }} }} ]"""
TOOLS = os.environ.get("VPC_TOOLS") or os.path.expanduser("~/.cache/vpc-tools")     # unpacked, not installed
PR_SET_PDEATHSIG = 1
libc = ctypes.CDLL(None)
running: dict = {}


def die_with_us():
    os.setsid()
    libc.prctl(PR_SET_PDEATHSIG, signal.SIGKILL)


def start(name, argv, env, folder):
    with open(f"{folder}/{name}.log", "w") as log:
        running[name] = subprocess.Popen(argv, env=env, stdin=subprocess.DEVNULL, stdout=log, stderr=log,
                                         preexec_fn=die_with_us)


def wait_for(there, what, seconds=30):
    end = time.monotonic() + seconds
    while not there():
        if time.monotonic() > end:
            raise SystemExit(f"{what} did not come")
        time.sleep(0.05)


def answers(name, path, env):
    return subprocess.run(["gdbus", "introspect", "--session", "-d", name, "-o", path], env=env,
                          capture_output=True).returncode == 0


def session(options, folder, env):
    """D-Bus, what gnome-shell sends its pictures through, and silent sound outputs; no real device."""
    with open(f"{folder}/bus.conf", "w") as file:
        file.write(BUS.format(folder))
    start("bus", ["dbus-daemon", f"--config-file={folder}/bus.conf", "--nofork"], env, folder)
    wait_for(lambda: os.path.exists(f"{folder}/bus"), "the bus")
    sinks, mic = options.get("sinks", []), options.get("mic")
    if "monitors" in options or sinks and shutil.which("pipewire-pulse"):
        pipewire(folder, env, sinks, mic)
    if sinks:
        if shutil.which("pipewire-pulse"):
            start("pulse", ["pipewire-pulse"], env, folder)
        else:
            pulseaudio(folder, env, sinks, mic)
        wait_for(lambda: os.path.exists(f"{folder}/pulse/native"), "the sound server")


def pipewire(folder, env, sinks, mic):
    os.makedirs(f"{folder}/config/pipewire/pipewire.conf.d")
    for name, kind in [(sink, "Audio/Sink") for sink in sinks] + [("mic", "Audio/Source/Virtual")] * bool(mic):
        with open(f"{folder}/config/pipewire/pipewire.conf.d/{name}.conf", "w") as file:
            file.write(SINK.format(name, kind))
    start("pipewire", ["pipewire"], env, folder)
    wait_for(lambda: os.path.exists(f"{folder}/pipewire-0"), "PipeWire")
    program, more = shutil.which("wireplumber"), {}
    if not program:                                 # an Ubuntu without it: the unpacked one
        program, lib, share = f"{TOOLS}/usr/bin/wireplumber", f"{TOOLS}/usr/lib/x86_64-linux-gnu", f"{TOOLS}/usr/share"
        more = {"LD_LIBRARY_PATH": lib, "WIREPLUMBER_MODULE_DIR": f"{lib}/wireplumber-0.4",
                "WIREPLUMBER_CONFIG_DIR": f"{share}/wireplumber", "WIREPLUMBER_DATA_DIR": f"{share}/wireplumber"}
    helps = subprocess.run([program, "--help"], env=env | more, capture_output=True, text=True).stdout
    # only the rules, never the monitors of real devices: 0.5 (Ubuntu 25.04 on) and 0.4 name that differently
    profile = ["-p", "policy"] if "--profile" in helps else ["-c", "policy.conf"]
    start("wireplumber", [program, *profile], env | more, folder)


def pulseaudio(folder, env, sinks, mic):
    """What Ubuntu up to 22.04 plays through. It loads nothing but what stands here."""
    lines = [f"load-module module-null-sink sink_name={name}" for name in sinks]
    lines += ["load-module module-null-source source_name=mic", "set-default-source mic"] * bool(mic)
    lines.append(f"load-module module-native-protocol-unix socket={folder}/pulse/native auth-anonymous=1")
    os.makedirs(f"{folder}/pulse", mode=0o700)
    with open(f"{folder}/pulse.pa", "w") as file:
        file.write("\n".join(lines) + "\n")
    start("pulse", ["pulseaudio", "-n", "-F", f"{folder}/pulse.pa", "--daemonize=no", "--exit-idle-time=-1",
                    "--use-pid-file=false", "--disable-shm=true"], env, folder)


def shell(options, folder, env):
    argv = ["gnome-shell", "--headless", "--wayland-display", "wayland-0", "--no-x11"]
    for monitor in options["monitors"]:
        argv += ["--virtual-monitor", monitor]
    start("shell", argv, env, folder)
    wait_for(lambda: answers("org.gnome.Mutter.ScreenCast", "/org/gnome/Mutter/ScreenCast", env), "gnome-shell", 60)
    wait_for(lambda: answers("org.gnome.Shell", "/org/gnome/Shell", env), "the shell on the bus")

    def overview(method, *more):
        return subprocess.run(["gdbus", "call", "--session", "-d", "org.gnome.Shell", "-o", "/org/gnome/Shell", "-m",
                               f"org.freedesktop.DBus.Properties.{method}", "org.gnome.Shell", "OverviewActive", *more],
                              env=env, capture_output=True, text=True).stdout

    def closed():
        overview("Set", "<false>")
        time.sleep(0.1)
        return "false" in overview("Get")
    # It opens its overview when its start is over, seconds after it is on the bus on a busy PC. A window that comes
    # before that is behind it, and no key or click reaches it.
    end = time.monotonic() + 15             # a GNOME that starts without it is there all the same
    while "true" not in overview("Get") and time.monotonic() < end:
        time.sleep(0.05)
    wait_for(closed, "the desktop behind the overview")


def x11(options, folder, env):
    read, write = os.pipe()
    argv = [options["x11"], "-displayfd", str(write), "-noreset", "-retro", "-nolisten", "tcp", "-screen", "0",
            options.get("screen", "1920x1080") + "x24", "+extension", "RANDR"]
    with open(f"{folder}/x.log", "w") as log:
        running["x"] = subprocess.Popen(argv, env=env, pass_fds=[write], stdin=subprocess.DEVNULL, stdout=log,
                                        stderr=log, preexec_fn=die_with_us)
    os.close(write)
    number = os.read(read, 20).decode().strip()
    if not number:
        raise SystemExit("Xvfb did not start")
    env["DISPLAY"], env["XDG_SESSION_TYPE"] = f":{number}", "x11"
    env.pop("WAYLAND_DISPLAY", None)


def main():
    options = json.loads(sys.argv[1])
    folder = tempfile.mkdtemp(prefix="vpcd")
    os.chmod(folder, 0o700)
    # PULSE_SERVER: only the private one; without it a client would start a sound server on the real devices
    env = {"HOME": f"{folder}/home", "PATH": "/usr/bin:/bin", "LANG": "C.UTF-8", "XDG_RUNTIME_DIR": folder,
           "PULSE_SERVER": f"unix:{folder}/pulse/native",
           # one list of GStreamer's plugins for all desks, as a user has it: built anew it costs seconds of each start
           "GST_REGISTRY": f"{TOOLS}/gstreamer-registry.bin",
           "XDG_CONFIG_HOME": f"{folder}/config", "XDG_DATA_HOME": f"{folder}/data",
           "XDG_CACHE_HOME": f"{folder}/cache", "XDG_STATE_HOME": f"{folder}/state", "GSETTINGS_BACKEND": "memory",
           "NO_AT_BRIDGE": "1", "GTK_A11Y": "none", "XDG_SESSION_TYPE": "wayland", "WAYLAND_DISPLAY": "wayland-0",
           "DBUS_SESSION_BUS_ADDRESS": f"unix:path={folder}/bus", "DBUS_SYSTEM_BUS_ADDRESS": f"unix:path={folder}/bus",
           **options.get("env", {})}
    for name in ("home", "config", "data", "cache", "state"):
        os.mkdir(f"{folder}/{name}")
    signal.signal(signal.SIGTERM, lambda *_: sys.exit(1))
    try:
        session(options, folder, env)
        (x11 if "x11" in options else shell)(options, folder, env)
        print(json.dumps({"env": env, "pids": {name: one.pid for name, one in running.items()}}), flush=True)
        sys.stdin.read()
    finally:
        for one in reversed(list(running.values())):
            try:
                os.killpg(one.pid, signal.SIGKILL)
            except ProcessLookupError:
                pass
            one.wait()
        shutil.rmtree(folder, ignore_errors=True)


if __name__ == "__main__":
    main()
