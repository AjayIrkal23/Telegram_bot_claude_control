"""A private GNOME Shell for the tests of the desktop: /usr/bin/python3 -I shell.py '{"monitors": ["1280x720"]}'

Own D-Bus, home and runtime folder; the real session is never seen. `monitors` starts it headless on Wayland with virtual
monitors; {"x11": "/path/Xvfb"} starts it on X11 on a private X server, as girni runs. No PipeWire: nothing here looks at
the picture. Prints {"env": {...}} when it is there and lives until its standard input ends, so nothing of it survives the
test that started it, also when that is killed."""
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
</policy></busconfig>"""
PR_SET_PDEATHSIG = 1
libc = ctypes.CDLL(None)
running: list = []


def die_with_us():
    os.setsid()
    libc.prctl(PR_SET_PDEATHSIG, signal.SIGKILL)


def start(argv, env, log, **more):
    with open(log, "w") as out:
        running.append(subprocess.Popen(argv, env=env, stdin=subprocess.DEVNULL, stdout=out, stderr=out,
                                        preexec_fn=die_with_us, **more))


def wait_for(there, what, seconds=60):
    end = time.monotonic() + seconds
    while not there():
        if time.monotonic() > end or any(one.poll() is not None for one in running):
            raise SystemExit(f"{what} did not come")
        time.sleep(0.1)


def on_bus(env, name):
    said = subprocess.run(["gdbus", "call", "--session", "-d", "org.freedesktop.DBus", "-o", "/org/freedesktop/DBus",
                           "-m", "org.freedesktop.DBus.NameHasOwner", name], env=env, capture_output=True, text=True)
    return said.stdout.startswith("(true")


def x_server(binary, folder, env):
    read, write = os.pipe()
    start([binary, "-displayfd", str(write), "-noreset", "-nolisten", "tcp", "-screen", "0", "1920x1080x24"], env,
          f"{folder}/x.log", pass_fds=[write])
    os.close(write)
    number = os.read(read, 20).decode().strip()
    if not number:
        raise SystemExit("Xvfb did not start")
    env.update(DISPLAY=f":{number}", XDG_SESSION_TYPE="x11", GDK_BACKEND="x11", LIBGL_ALWAYS_SOFTWARE="1",
               __GLX_VENDOR_LIBRARY_NAME="mesa")


def shell(options, folder, env):
    if "x11" in options:
        x_server(options["x11"], folder, env)
        start(["gnome-shell", "--x11"], env, f"{folder}/shell.log")
    else:
        env.update(XDG_SESSION_TYPE="wayland", WAYLAND_DISPLAY="wayland-0", GDK_BACKEND="wayland")
        argv = ["gnome-shell", "--headless", "--wayland-display", "wayland-0", "--no-x11"]
        for monitor in options["monitors"]:
            argv += ["--virtual-monitor", monitor]
        start(argv, env, f"{folder}/shell.log")
    wait_for(lambda: on_bus(env, "org.gnome.Shell") and on_bus(env, "org.gnome.Mutter.DisplayConfig"), "gnome-shell")
    leave_overview(env)


def overview(env, *value):
    method = ["Set", "org.gnome.Shell", "OverviewActive", f"<{value[0]}>"] if value else \
        ["Get", "org.gnome.Shell", "OverviewActive"]
    return subprocess.run(["gdbus", "call", "--session", "-d", "org.gnome.Shell", "-o", "/org/gnome/Shell", "-m",
                           f"org.freedesktop.DBus.Properties.{method[0]}", *method[1:]], env=env,
                          capture_output=True, text=True).stdout


def leave_overview(env):
    """It opens in the overview when its start animation ends, and there no window can be brought to the front."""
    end = time.monotonic() + 20
    while "true" not in overview(env) and time.monotonic() < end:
        time.sleep(0.1)
    wait_for(lambda: overview(env, "false") is not None and "false" in overview(env), "the desktop", 20)


def settings(config, extensions):
    """Without the welcome dialog of a first login, which takes the keyboard from every window."""
    path = f"{config}/glib-2.0/settings/keyfile"
    if os.path.exists(path):                # kept from the login before
        return
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path, "w") as file:
        file.write(f"[org/gnome/shell]\nenabled-extensions={extensions!r}\nwelcome-dialog-last-shown-version='999'\n"
                   "[org/gnome/desktop/session]\nidle-delay=uint32 0\n")


def main():
    options = json.loads(sys.argv[1])
    folder = tempfile.mkdtemp(prefix="vpcs")
    os.chmod(folder, 0o700)
    env = {"HOME": f"{folder}/home", "PATH": "/usr/bin:/bin", "LANG": "C.UTF-8", "XDG_RUNTIME_DIR": folder,
           "XDG_CONFIG_HOME": f"{folder}/config", "XDG_DATA_HOME": f"{folder}/data",
           "XDG_CACHE_HOME": f"{folder}/cache", "XDG_DATA_DIRS": "/usr/share", "GSETTINGS_BACKEND": "keyfile",
           "NO_AT_BRIDGE": "1", "GTK_A11Y": "none",
           "DBUS_SESSION_BUS_ADDRESS": f"unix:path={folder}/bus", "DBUS_SYSTEM_BUS_ADDRESS": f"unix:path={folder}/bus",
           **options.get("env", {})}
    for name in ("home", "config", "data", "cache"):
        os.makedirs(env.get(f"XDG_{name.upper()}_HOME", f"{folder}/{name}"), exist_ok=True)
    settings(env["XDG_CONFIG_HOME"], options.get("extensions", []))
    signal.signal(signal.SIGTERM, lambda *_: sys.exit(1))
    try:
        with open(f"{folder}/bus.conf", "w") as file:
            file.write(BUS.format(folder))
        start(["dbus-daemon", f"--config-file={folder}/bus.conf", "--nofork"], env, f"{folder}/bus.log")
        wait_for(lambda: os.path.exists(f"{folder}/bus"), "the bus")
        shell(options, folder, env)
        print(json.dumps({"env": env, "pids": [one.pid for one in running]}), flush=True)
        sys.stdin.read()
    finally:
        for one in reversed(running):
            try:
                os.killpg(one.pid, signal.SIGKILL)
            except ProcessLookupError:
                pass
            one.wait()
        shutil.rmtree(folder, ignore_errors=True)


if __name__ == "__main__":
    main()
