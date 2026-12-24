"""A PC for the tests of the settings: the two gi helpers that only read the disk or write the private keyfile run for
real; every other program is answered from this state, and writes change it. A command that nobody named fails the test,
so that nothing real runs by accident."""
import asyncio
import json
from pathlib import Path

from data.desktop.private import private_env, tripwire

from vpc.agent import env as programs
from vpc.agent.context import local_ctx

HELPER_DIR = str(Path(__file__).resolve().parents[3] / "agent" / "helpers")
REAL_HELPERS = ("gsettings.py", "apps.py")
REAL = programs.run


class Machine:
    def __init__(self, tmp: Path, session: str = "wayland", shared: bool = False, pc: str = "mercy"):
        self.env = private_env(tmp) | {"XDG_SESSION_TYPE": session}
        self.tmp, self.ran = tmp, []
        self.lacks: set = set()                 # (schema, key) that this version of GNOME does not have
        profiles = [{"Profile": {"type": "s", "data": name}} for name in ("power-saver", "balanced", "performance")]
        self.bus = {"DisabledUntilTomorrow": False, "ActiveProfile": "balanced", "AutomaticLogin": True,
                    "Profiles": profiles,
                    "PrettyHostname": "", "Hostname": pc, "ReportCrashes": True, "AutomaticallyReportCrashes": False,
                    "ConnectivityCheckAvailable": True, "ConnectivityCheckEnabled": True, "Language": "en_US.UTF-8"}
        self.extensions = {"ding@rastersoft.com": True, "ubuntu-dock@ubuntu.com": True,
                           "tiling-assistant@ubuntu.com": False}
        self.units = {"suspend.target": "masked", "ssh.service": "enabled", "rygel.service": "disabled"}
        self.insights = False
        self.housekeeping = True
        self.answers: list = []                 # (argv prefix, (rc, out, err)) put before the rest
        self.ctx = local_ctx({"pc": pc, "host": f"{pc}.test", "shared": shared, "state_dir": str(tmp / "state")})

    def install(self, monkeypatch):
        async def session_env(extra=None):
            return dict(self.env)
        monkeypatch.setattr(programs, "desktop_env", session_env)
        monkeypatch.setattr(programs, "run", self.run)
        for name in ("installed",):
            monkeypatch.setattr(f"vpc.agent.desktop.probe.{name}", lambda program: program != "ddcutil")

    async def run(self, argv, stdin=None, timeout=20, env=None):
        if argv[:2] == ["/usr/bin/python3", "-I"] and argv[3].startswith(HELPER_DIR):
            assert argv[3].rsplit("/", 1)[1] in REAL_HELPERS, f"{argv[3]} must be faked"
            tripwire(env)
            rc, out, err = await REAL(argv, stdin, timeout, env)
            if self.lacks and argv[3].endswith("gsettings.py"):
                asked = json.loads(stdin)["ops"]
                results = [{"ok": False, "why": "key"} if (op.get("schema"), op.get("key")) in self.lacks else found
                           for op, found in zip(asked, json.loads(out)["results"])]
                out = json.dumps({"results": results})
            return rc, out, err
        self.ran.append(list(argv))
        await asyncio.sleep(0)
        for prefix, answer in self.answers:
            if argv[:len(prefix)] == list(prefix):
                return answer
        return self.answer(argv)

    def answer(self, argv):
        done = (0, "", "")
        match argv:
            case ["busctl", *rest]:
                return self.busctl(rest)
            case ["gnome-extensions", "list", "--enabled"]:
                return 0, "\n".join(u for u, on in self.extensions.items() if on), ""
            case ["gnome-extensions", "list"]:
                return 0, "\n".join(self.extensions), ""
            case ["gnome-extensions", "enable" | "disable" as what, uuid]:
                self.extensions[uuid] = what == "enable"
                return done
            case ["systemctl", "is-enabled", unit] | ["systemctl", "--user", "is-enabled", unit]:
                state = self.units.get(unit)
                return (0 if state == "enabled" else 1), (state or "") + "\n", ""
            case ["timedatectl", "show", "-p", "NTP", "--value"]:
                return 0, "yes\n", ""
            case ["timedatectl", "show", "-p", "Timezone", "--value"]:
                return 0, "Asia/Kolkata\n", ""
            case ["localectl", "status"]:
                return 0, "   X11 Layout: us\n", ""
            case ["locale", "-a"]:
                return 0, "C.utf8\nen_US.utf8\nen_IN.utf8\nde_DE.utf8\n", ""
            case ["gnome-shell", "--version"]:
                return 0, "GNOME Shell 50.1\n", ""
            case ["fwupdmgr", "security"]:
                return 0, "Host Security ID: \x1b[1mHSI:1!\x1b[0m (v2.1.6)\n", ""
            case ["ubuntu-insights", "consent"]:
                return 0, f"linux: {str(self.insights).lower()}\n", ""
            case ["ubuntu-insights", "consent", "-s", value]:
                self.insights = value == "true"
                return done
            case ["colormgr", *_]:
                return 0, "", ""
        raise AssertionError(f"this command was not expected: {argv}")

    def busctl(self, rest):
        words = [w for w in rest if w not in ("--user", "--system", "--json=short")]
        verb, *args = words
        if verb == "get-property":
            value = self.bus.get(args[-1])
            if value is None:
                return 1, "", "no such property"
            return 0, json.dumps({"data": value}), ""
        if verb == "set-property":
            self.bus[args[3]] = args[5] == "true"
            return 0, "", ""
        if verb == "call":
            method = args[3]
            if method == "NameHasOwner":
                return 0, json.dumps({"data": [self.housekeeping]}), ""
            if method in ("SetFormatsLocale", "SetLanguage", "EmptyTrash", "RemoveTempFiles"):
                if method == "SetLanguage":
                    self.bus["Language"] = args[-1]
                return 0, "", ""
            if method == "GetManagedObjects":
                return 0, json.dumps({"data": [{}]}), ""
            if method == "GetCurrentState":
                return 1, "", "no shell"
        raise AssertionError(f"this busctl call was not expected: {rest}")
