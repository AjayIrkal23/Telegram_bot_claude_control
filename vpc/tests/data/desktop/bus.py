"""A private D-Bus of a test, and a stand-in for a service on it: /usr/bin/python3 bus.py NAME PATH IFACE MEMBER owns
NAME and sends that signal at each SIGUSR1. Nothing of it reaches a real bus."""
import signal
import subprocess
import sys
import time
from pathlib import Path

if __name__ != "__main__":                      # the stand-in itself needs none of it
    from data.desktop.private import private_env, tripwire

DCONF = "/usr/libexec/dconf-service"
CONFIG ="""<!DOCTYPE busconfig PUBLIC "-//freedesktop//DTD D-Bus Bus Configuration 1.0//EN"
 "http://www.freedesktop.org/standards/dbus/1.0/busconfig.dtd">
<busconfig><type>session</type><listen>unix:path={0}/bus</listen>
<policy context="default"><allow send_destination="*" eavesdrop="true"/><allow eavesdrop="true"/><allow own="*"/>
</policy></busconfig>"""


class Bus:
    """with Bus(folder) as env: the session bus and the system bus of this test."""

    def __init__(self, folder: Path):
        self.folder, self.services = folder, []
        self.address = f"unix:path={folder}/bus"
        self.env = {"DBUS_SESSION_BUS_ADDRESS": self.address, "DBUS_SYSTEM_BUS_ADDRESS": self.address}

    def __enter__(self):
        (self.folder / "bus.conf").write_text(CONFIG.format(self.folder))
        self.daemon = subprocess.Popen(["dbus-daemon", f"--config-file={self.folder}/bus.conf", "--nofork"])
        end = time.monotonic() + 10
        while not (self.folder / "bus").exists():
            assert time.monotonic() < end, "the private bus did not come"
            time.sleep(0.01)
        return self

    def service(self, *what: str) -> subprocess.Popen:
        made = subprocess.Popen(["/usr/bin/python3", "-I", "-B", __file__, *what], env=self.env,
                                stdout=subprocess.PIPE, text=True)
        assert made.stdout.readline().strip() == "owned"
        self.services.append(made)
        return made

    def dconf(self) -> subprocess.Popen:
        """The settings of this test lie in a dconf of its own, as on a real PC. A keyfile tells of a change only while
        the user has an inotify watch left, and on a PC where much runs at once there may be none."""
        self.env["GSETTINGS_BACKEND"] = "dconf"
        env = private_env(self.folder) | self.env
        tripwire(env)
        made = subprocess.Popen([DCONF], env=env, stderr=subprocess.DEVNULL)
        self.services.append(made)
        end = time.monotonic() + 10
        while subprocess.run(["busctl", f"--address={self.address}", "status", "ca.desrt.dconf"],
                             capture_output=True).returncode:
            assert time.monotonic() < end, "dconf-service did not come"
            time.sleep(0.05)
        return made

    def __exit__(self, *_):
        for one in [*self.services, self.daemon]:
            one.kill()
            one.wait()


def serve(name: str, path: str, iface: str, member: str) -> None:
    from gi.repository import Gio, GLib
    loop = GLib.MainLoop()
    bus = Gio.bus_get_sync(Gio.BusType.SESSION)

    def send() -> bool:
        bus.emit_signal(None, path, iface, member, None)
        return True
    GLib.unix_signal_add(GLib.PRIORITY_DEFAULT, signal.SIGUSR1, send)
    Gio.bus_own_name_on_connection(bus, name, Gio.BusNameOwnerFlags.NONE,
                                   lambda *_: print("owned", flush=True), None)
    loop.run()


if __name__ == "__main__":
    serve(*sys.argv[1:])
