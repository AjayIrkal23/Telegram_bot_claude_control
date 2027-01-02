"""A PC made of a folder for the installer's tests: a root tree, a release in the form of the package, programs that
stand in for systemctl, apt, dpkg-query, loginctl, runuser, sudo and the rest (installfakes_parts.py), and stand-ins
for the parts of other packages. Nothing of this PC is read or changed."""
import hashlib
import json
import os
import shutil
import subprocess
import threading
from pathlib import Path

from installfakes_parts import FAKE, NAMES, USER, fake_venv, install_standins
from vpc.install import calls_user, fileops, plan, rootpart, state
from vpc.install.ctx import SAFE_PATH, Ctx, Failed
from vpc.install.journal import Journal
from vpc.install.log import Log
from vpc.install.run import run as carry

VPC = Path(__file__).resolve().parents[1]
HOME = "/home/u"
PROGRAM = "/usr/lib/docketrun-assist"
BUILD = "2026-12-25.1"
TOKEN, PIN, PASSWORD = "123456:SECRET-token-of-the-bot", "482913", "hunter2-hunter2"
KEY, JOIN = "front-key-secret", "join-secret-of-the-server"
# the setup's own notes and what the bot writes while it runs are not part of what a run has to leave as it was
OWN = ("var/lib/vpc-setup", "run/vpc", f"{HOME[1:]}/.local/state/claude-rc-bot")


class _Direct(Ctx):
    """The user's calls in this process, through the same JSON as over the pipe: a sweep of failures takes seconds."""

    def user_call(self, name, args, timeout=60):
        given = json.loads(json.dumps({"args": args, "root": str(self.root), "home": self.home}))

        def start(argv, **more):
            if fake_venv(argv):
                return subprocess.CompletedProcess(argv, 0, "", "")
            return subprocess.run(argv, env={"PATH": self.env["PATH"], "HOME": self.home}, **more)

        now = [0.0]                             # a wait takes no time, but it counts
        try:
            user = calls_user.User(given, run=start, sleep=lambda s: now.__setitem__(0, now[0] + s),
                                   clock=lambda: now[0])
            return json.loads(json.dumps(calls_user.CALLS[name](user, given["args"])))
        except Exception as error:                  # noqa: BLE001 - as calls_user.main does
            raise Failed(self.log.scrub(str(error) or type(error).__name__)) from None


class Bench:
    def __init__(self, folder: Path, monkeypatch, process: bool = False):
        self.folder, self.process, self.told, self.asked = Path(folder), process, [], []
        self.root, self.fakes = self.folder / "root", self.folder / "fakes"
        self.bin, self.state = self.fakes / "bin", self.fakes / "state"
        for path in ("enabled", "active", "pkg", "unknown", "needs"):
            (self.state / path).mkdir(parents=True)
        self.bin.mkdir()
        (self.fakes / "fake").write_text(FAKE)
        (self.fakes / "fake").chmod(0o755)
        for name in NAMES:
            (self.bin / name).symlink_to(self.fakes / "fake")
            (self.bin / f"{name}.dir").symlink_to(self.bin)            # how a fake finds its folder
        (self.fakes / "user.py").write_text(
            USER.format(vpc=str(VPC), top=str(VPC.parent), tests=str(VPC / "tests")))
        # the folders that an Ubuntu with a desktop has before any setup
        for path in ("etc/systemd/system", "opt", "var/lib", "var/log", "run", "usr/local/bin", "usr/local/lib",
                     f"{HOME[1:]}/.config/systemd/user", f"{HOME[1:]}/.local/share/gnome-shell/extensions",
                     f"{HOME[1:]}/.local/state"):
            (self.root / path).mkdir(parents=True, exist_ok=True)
        self.facts = {"user": "u", "uid": os.getuid(), "group": "u", "home": HOME, "desktop": "gnome",
                      "session": "wayland", "gnome": "46.2", "ubuntu": "24.04", "release_root": PROGRAM,
                      "claude": f"{HOME}/.local/bin/claude", "peers": {}, "installed": None}
        install_standins(monkeypatch, self.told, self.facts)
        self.release = self.make_release(BUILD)

    # ---- what is on this PC

    def path(self, path: str) -> Path:
        return self.root / path.lstrip("/")

    def put(self, path: str, text: str, mode: int = 0o644) -> None:
        fileops.write(self.path(path), text.encode(), mode)

    def make_release(self, build: str, note: str = "one"):
        """The package below /usr/lib/docketrun-assist: a small stand-in for every part, and the real units."""
        top = self.path(PROGRAM)
        fileops.gone(top)
        files = {"bot.py": f"# {note}\n", "vpc/__init__.py": "", "install/plan.py": f"# {note}\n",
                 "vpc/changes.json": json.dumps([{"build": build, "what": [note]}]),
                 "vpc/extension/gnome-42/metadata.json": '{"shell-version": ["42"]}',
                 "vpc/extension/gnome-46/metadata.json": '{"shell-version": ["46", "47"]}',
                 "web/index.html": f"<p>{note}</p>", f"web/assets/app-{note}.js": note, "door/vpc-door": "door",
                 "requirements-app.txt": "a==1\n", "requirements-bot.txt": "b==1\n"}
        for unit in (VPC / "systemd").iterdir():
            if unit.is_file():
                files[f"systemd/{unit.name}"] = unit.read_text()
        sums = {}
        for rel, text in files.items():
            place = top / rel if rel.startswith(("install/", "requirements-")) else top / "opt" / rel
            fileops.write(place, text.encode(), 0o644)
            sums[rel] = hashlib.sha256(text.encode()).hexdigest()
        shutil.copytree(VPC / "deb", top / "deb")
        fileops.write(top / "release.json", json.dumps({"build": build, "tried": [], "files": sums}).encode(), 0o644)
        self.release = plan.release(top)
        return self.release

    def old_bot(self) -> None:
        """The bot that runs on the PC before: its unit and its .env."""
        self.put("/etc/systemd/system/claude-rc-bot.service", "[Service]\nWorkingDirectory=/home/u/old-bot\n")
        self.put(f"{HOME}/old-bot/.env", f"TELEGRAM_BOT_TOKEN={TOKEN}\nALLOWED_USER_IDS=42\nPCS=a,b\nEXTRA=\n", 0o600)
        (self.state / "active/claude-rc-bot").touch()
        (self.state / "enabled/claude-rc-bot").touch()
        self.facts["bot"] = {"env": f"{HOME}/old-bot/.env"}

    def installed(self, form: str = "app", **more) -> None:
        """The facts of a PC where a setup has run."""
        self.facts["installed"] = {"form": form, "name": "girni", "host": "pc.example", "build": BUILD, **more}
        self.facts["answers"] = {key: value for key, value in answers().items() if key not in ("pin", "bot", "front")}
        self.facts.pop("bot", None)

    # ---- a run

    def wire(self, ctx: Ctx) -> None:
        """Points a context at the made-up PC."""
        if not self.process:
            ctx.__class__ = _Direct
        ctx.env = {"PATH": f"{self.bin}:{SAFE_PATH}"}
        ctx.chown, ctx.sleep = lambda *a: None, lambda s: None
        ctx.ask = lambda sock, message: self.asked.append(message) or {"ok": True, "data": {}}
        ctx.online = lambda: not (self.state / "offline").exists()

    def ctx(self) -> Ctx:
        ctx = Ctx(self.root, "u", os.getuid(), os.getgid(), HOME)
        self.wire(ctx)
        ctx.log = Log(state.folder(self.root) / "setup.log")
        ctx.journal = Journal(state.folder(self.root) / "journal")
        ctx.note("facts", dict(self.facts))
        return ctx

    def plan(self, kind: str, told: dict | None = None) -> list:
        return plan.plan(kind, answers() if told is None else told, self.facts, self.release)

    def run(self, kind: str, told: dict | None = None, stop=None, todo=None, ctx=None):
        told = answers() if told is None else told
        ctx = ctx or self.ctx()
        rootpart.hide(ctx, {"answers": told, "front": told.get("front")})
        self.rows = []
        return carry(self.plan(kind, told) if todo is None else todo, lambda *row: self.rows.append(row),
                     stop or threading.Event(), ctx, kind)

    # ---- what is there afterwards

    def tree(self) -> dict:
        """Every file and folder of the PC with its mode and content, but the setup's own notes."""
        out = {}
        for path in sorted(self.root.rglob("*")):
            rel = path.relative_to(self.root).as_posix()
            if rel.startswith(OWN):
                continue
            mode = path.lstat().st_mode
            out[rel] = (mode, path.read_bytes() if path.is_file() and not path.is_symlink() else None)
        return out

    def system(self) -> dict:
        found = {name: sorted(one.name for one in (self.state / name).iterdir())
                 for name in ("enabled", "active", "pkg")}
        extensions = self.state / "extensions"
        return found | {"linger": (self.state / "linger").exists(),
                        "extensions": extensions.read_text().strip() if extensions.exists() else "@as []"}


def answers(**more) -> dict:
    """What the window hands over for a PC with an address and a bot of its own."""
    server = "line:" + json.dumps({"domain": "example", "front": {"addr": "1.2.3.4", "cert_sha256": "c" * 64},
                                   "join": JOIN, "pc": {"host": "pc.example"}})
    return {"name": "girni", "server": server, "front": {"host": "pc.example", "key": KEY},
            "bot": {"token": TOKEN}, "owner": 42, "folders": [f"{HOME}/CODE"], "pin": PIN,
            "login": {"how": "new", "user": "u", "password": PASSWORD}, "shared": {"who": "no"}, **more}
