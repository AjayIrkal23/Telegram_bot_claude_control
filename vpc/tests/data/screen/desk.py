"""A private desktop for the tests: /usr/bin/python3 -I desk.py '{"monitors": ["1920x1080"]}'

Own D-Bus, PipeWire, home and runtime folder; gnome-shell runs headless with virtual monitors and never sees the real
session. Prints {"env": {...}, "pids": {...}} when it is there and lives until its standard input ends, so nothing of
it survives the test that started it, also when that is killed.

{"x11": "/path/Xvfb"} gives an X server without a window manager instead."""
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
 node.name = {0} media.class = Audio/Sink object.linger = true audio.position = [ FL FR ] }} }} ]"""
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
    """D-Bus and PipeWire, with two silent sound outputs and no real device."""
    with open(f"{folder}/bus.conf", "w") as file:
        file.write(BUS.format(folder))
    start("bus", ["dbus-daemon", f"--config-file={folder}/bus.conf", "--nofork"], env, folder)
    wait_for(lambda: os.path.exists(f"{folder}/bus"), "the bus")
    os.makedirs(f"{folder}/config/pipewire/pipewire.conf.d")
    for sink in options.get("sinks", []):
        with open(f"{folder}/config/pipewire/pipewire.conf.d/{sink}.conf", "w") as file:
            file.write(SINK.format(sink))
    start("pipewire", ["pipewire"], env, folder)
    wait_for(lambda: os.path.exists(f"{folder}/pipewire-0"), "PipeWire")
    start("wireplumber", ["wireplumber", "-p", "policy"], env, folder)
    if options.get("sinks"):
        start("pulse", ["pipewire-pulse"], env, folder)
        wait_for(lambda: os.path.exists(f"{folder}/pulse/native"), "the sound server")


def shell(options, folder, env):
    argv = ["gnome-shell", "--headless", "--wayland-display", "wayland-0", "--no-x11"]
    for monitor in options["monitors"]:
        argv += ["--virtual-monitor", monitor]
    start("shell", argv, env, folder)
    wait_for(lambda: answers("org.gnome.Mutter.ScreenCast", "/org/gnome/Mutter/ScreenCast", env), "gnome-shell", 60)
    wait_for(lambda: answers("org.gnome.Shell", "/org/gnome/Shell", env), "the shell on the bus")
    for _ in range(40):                     # it opens in the overview; a window needs the desktop
        subprocess.run(["gdbus", "call", "--session", "-d", "org.gnome.Shell", "-o", "/org/gnome/Shell", "-m",
                        "org.freedesktop.DBus.Properties.Set", "org.gnome.Shell", "OverviewActive", "<false>"],
                       env=env, capture_output=True)
        time.sleep(0.1)
        got = subprocess.run(["gdbus", "call", "--session", "-d", "org.gnome.Shell", "-o", "/org/gnome/Shell", "-m",
                              "org.freedesktop.DBus.Properties.Get", "org.gnome.Shell", "OverviewActive"],
                             env=env, capture_output=True, text=True).stdout
        if "false" in got:
            break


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
    env = {"HOME": f"{folder}/home", "PATH": "/usr/bin:/bin", "LANG": "C.UTF-8", "XDG_RUNTIME_DIR": folder,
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
