"""The fake PC of the desktop's tests: Mutter, the portal store, snapd, the extension or Wnck, colord, the sharing tools
and notify-send, answered from a state that the calls change. The gi helpers that would reach a session are faked here
too."""
import json

from data.desktop import states
from data.desktop.machine import Machine

from vpc.agent import env as programs

STORE = {("background", "background"): {"org.gnome.Calculator": ["yes"], "snap.firefox": ["no"]},
         ("screenshot", "screenshot"): {"org.gnome.Calculator": ["no"]},
         ("devices", "camera"): {"snap.firefox": ["yes"]},
         ("location", "location"): {"snap.firefox": ["EXACT", "194250126525"]},
         ("gnome", "shortcuts-inhibitor"): {"org.gnome.Calculator.desktop": ["DENIED"]}}
APPS = [{"id": "org.gnome.Calculator.desktop", "name": "Calculator", "icon": "calc", "file": "/a/calc.desktop",
         "snap": None},
        {"id": "firefox_firefox.desktop", "name": "Firefox", "icon": "firefox", "file": "/s/firefox.desktop",
         "snap": "firefox"}]
SNAP_LIST = """Interface          Plug                  Slot             Notes
camera             firefox:camera        :camera          -
removable-media    firefox:removable-media  -             -
content[gnome-42]  firefox:gnome-42      gnome-42:gnome   -
"""
WINDOWS = [{"id": 11, "title": "a <b>doc</b>", "app": "org.gnome.Calculator.desktop", "pid": 0, "monitor": 0,
            "focused": True, "minimized": False}]
COLOURS = """Object Path:   /org/freedesktop/ColorManager/devices/one
Enabled:       Yes
Model:         LS24
Vendor:        Samsung
Profile 1:     icc-aaa
               /x/a.icc
Profile 2:     icc-bbb
               /x/b.icc
"""


class Desk(Machine):
    def __init__(self, tmp, **more):
        super().__init__(tmp, **more)
        self.mutter = states.girni() if self.env["XDG_SESSION_TYPE"] == "x11" else states.mercy()
        self.store = {key: dict(value) for key, value in STORE.items()}
        self.windows = [dict(one) for one in WINDOWS]
        self.has_extension = self.env["XDG_SESSION_TYPE"] != "x11"
        self.clip = ""
        self.helpers: list = []                 # what was asked of the faked helpers
        (tmp / "apps").mkdir()
        self.apps = [one | {"file": str(tmp / "apps" / one["id"])} for one in APPS]
        for one in self.apps:
            (tmp / "apps" / one["id"]).write_text(f"[Desktop Entry]\nName={one['name']}\nExec=true\n")

    async def run(self, argv, stdin=None, timeout=20, env=None):
        if argv[:2] == ["/usr/bin/python3", "-I"]:
            name = argv[3].rsplit("/", 1)[1]
            if name in ("extension.py", "wnck.py", "clipboard.py"):
                ask = json.loads(stdin)
                self.helpers.append((name, ask))
                return 0, json.dumps(getattr(self, name.removesuffix(".py"))(ask)), ""
            if name == "apps.py" and json.loads(stdin)["op"] == "list":
                return 0, json.dumps(self.apps), ""
        return await super().run(argv, stdin, timeout, env)

    def extension(self, ask):
        method, arg = ask["method"], ask["arg"]
        if method == "Windows":
            return {"value": json.dumps(self.windows)}
        if method == "SetClipboard":
            self.clip = arg
        if method == "Close":
            self.windows = [w for w in self.windows if w["id"] != arg]
        return {"value": self.clip if method == "GetClipboard" else None}

    def wnck(self, ask):
        if ask["op"] == "list":
            return self.windows
        self.windows = [w for w in self.windows if not (ask["op"] == "close" and w["id"] == ask["id"])]
        return True

    def clipboard(self, ask):
        return {"text": self.clip}

    def answer(self, argv):
        done = (0, "", "")
        match argv:
            case ["busctl", "--user", "--json=short", "call", "org.freedesktop.DBus", *_, "s", name]:
                there = self.has_extension if name == "in.docketrun.Pc1" else True
                return 0, json.dumps({"data": [there]}), ""
            case ["busctl", "--user", "--json=short", "call", "org.gnome.Mutter.DisplayConfig", _, _, method, *args]:
                if method == "GetCurrentState":
                    return 0, json.dumps({"data": self.mutter}), ""
                try:
                    self.mutter = states.applied(self.mutter, args[1:])
                except states.Refused as error:
                    return 1, "", f"Call failed: {error}\n"
                return done
            case ["busctl", "--user", "--json=short", "call", "org.freedesktop.impl.portal.PermissionStore", *rest]:
                return self.portal(rest)
            case ["snap", "connections", "--", "firefox"]:
                return 0, SNAP_LIST, ""
            case ["notify-send", *_] | ["grdctl", *_] | ["systemctl", "--user", *_] if "is-enabled" not in argv:
                return done
            case ["colormgr", "get-devices"]:
                return 0, COLOURS, ""
            case ["colormgr", "find-profile", profile]:
                return 0, f"Object Path:   /org/freedesktop/ColorManager/profiles/{profile}\nTitle:  {profile}\n", ""
            case ["colormgr", "device-make-profile-default" | "device-set-enabled", *_] | ["gio", "mime", *_]:
                return done
            case ["loginctl", *_]:
                return 0, "2\n", ""
        return super().answer(argv)

    def portal(self, rest):
        method, args = rest[2], rest[3:]
        if method == "Lookup":
            found = self.store.get((args[1], args[2]))
            return (0, json.dumps({"data": [found, {"type": "y", "data": 0}]}), "") if found else (1, "", "not found")
        signature, table, create, entry, app, count, *values = args        # SetPermission(s b s s as)
        assert signature == "sbssas" and create == "false" and int(count) == len(values)
        self.store[(table, entry)][app] = values
        return 0, "", ""


def install(monkeypatch, desk: Desk):
    desk.install(monkeypatch)

    async def yes():
        return True
    monkeypatch.setattr(programs, "desktop", yes)
