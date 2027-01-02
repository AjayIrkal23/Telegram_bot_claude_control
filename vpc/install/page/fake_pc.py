"""A made-up PC, a made-up Telegram and a made-up server for standin.py: the real Setup asks them, so every sentence
that is seen comes from the program itself. What each answers is written in the value that is typed. Not shipped."""
import base64
import json
import os
import time
from pathlib import Path

from vpc.install import line, reach, telegram
from vpc.install.probes import Probes
from vpc.install.steps.want import VENV

HOME = "/home/docketrun"
HOST = "pc-office-of-the-second-floor.docketrun-server.example.org"
LONG_BOT = "a_long_bot_name_of_32_letter_bot"
PEOPLE = {7: "Ajay Kumar", 8: ""}
TODAY = int(time.time())
FACTS = {"ubuntu": "22.04", "system": "Ubuntu 22.04.5 LTS", "arch": "amd64", "python": "3.10", "systemd": True,
         "desktop": "gnome", "gnome": "42", "session": "x11", "user": "docketrun", "uid": os.getuid(), "home": HOME,
         "hostname": "girni", "sudo": True, "others": {"users": ["deep"], "sessions": 1}, "installed": None, "bot": None,
         "bot_says": None, "claude": f"{HOME}/.local/bin/claude", "gh": "/usr/bin/gh", "free_mb": 560329, "kept": None,
         "run": None, "packages": [], "folders": [f"{HOME}/CODE_FILES", f"{HOME}/Documents"], "peers": {},
         "before_unit": False, "answers": None, "others_on_bot": False, "chrome": False, "linger": True, "git": {},
         "clock": True, "ipmi": False, "wake": "", "network_manager": True, "dpkg_broken": False, "pc_id": "0a1b2c3d"}
INSTALLED = {"name": "girni", "build": "2026-12-24.1", "form": "app", "host": "pc-k3v9.example.org", "at": TODAY - 86400,
             "user": "docketrun"}
BOT = {"bot": {"env": f"{HOME}/bot.env", "folder": f"{HOME}/bot", "unit": "claude-rc-bot"},
       "bot_says": {"name": "girni", "bot_id": 4242, "owners": [7], "folders": [f"{HOME}/CODE_FILES"]}}
SET_UP = BOT | {"installed": INSTALLED, "kept": {"pin": True, "host": INSTALLED["host"], "name": "girni"},
                "packages": ["curl", "iw", "ffmpeg", "poppler-utils", "x11-xserver-utils"],
                "answers": {"name": "girni", "shared": {"who": "no"}, "folders": [f"{HOME}/CODE_FILES"]}}
PEER = {"peers": {"aa": {"name": "mercy", "page": "theirs"}}, "others_on_bot": True}
RUN = {"kind": "new", "step": 7, "of": 12, "say": "Setting up the services", "direction": "on"}
PCS = {"mercy": {"id": "ffff0001", "name": "mercy", "host": "pc-m.example.org"},
       "laptop": {"id": "ffff0002", "name": "laptop", "host": ""},
       "taken": {"id": "ffff0003", "name": "studio", "host": ""}}
SCENES = {
    "new": {}, "alone": {"others": {"users": [], "sessions": 1}, "claude": None, "gh": None, "folders": []},
    "bot": BOT, "bots": BOT | {"bot_says": BOT["bot_says"] | {"owners": [7, 8]}},
    "nobody": BOT | {"bot_says": BOT["bot_says"] | {"owners": []}},
    "kept": {"kept": {"host": INSTALLED["host"], "name": "girni", "pin": True}},
    "debian": {"ubuntu": "", "system": "Debian GNU/Linux 12", "desktop": "none"}, "nosudo": {"sudo": False},
    "full": {"free_mb": 812}, "root": {"uid": 0, "user": "root"},
    "theirs": {"installed": INSTALLED | {"user": "deep"}}, "set": SET_UP,
    "all": SET_UP | PEER | {"before_unit": True, "python": "3.12"},
    "last": SET_UP | {"before_unit": True}, "botonly": SET_UP | {"installed": INSTALLED | {"form": "bot", "host": None}},
    "test": SET_UP | {"installed": INSTALLED | {"staging": True}, "claude": None, "gh": None},
    "broken": BOT | {"run": RUN}, "putback": {"run": RUN | {"direction": "back"}},
    "unremoved": SET_UP | {"run": RUN | {"kind": "remove", "say": "Taking away the services"}},
}


def make(scene: str, root: Path) -> dict:
    """The facts of a scene, with the few files of it that the program reads itself."""
    found = FACTS | SCENES[scene]
    home = root / HOME.lstrip("/")
    for folder in ("CODE_FILES", "Documents", "a-folder-with-a-very-long-name-that-goes-on-and-on-and-on/projects"):
        (home / folder).mkdir(parents=True, exist_ok=True)
    (home / "bot.env").write_text("TELEGRAM_BOT_TOKEN=4242:" + "made-up-token-of-the-bot-here\n")
    if scene == "all":
        (home / VENV).mkdir(parents=True, exist_ok=True)
        (home / VENV / "pyvenv.cfg").write_text("version = 3.10.12\n")
        (root / "opt/vpc.before").mkdir(parents=True, exist_ok=True)
        (root / "opt/vpc.before/release.json").write_text('{"build": "2026-12-20.3"}')
    return found


def _pack(data: dict) -> str:
    return line.PREFIX + base64.urlsafe_b64encode(json.dumps({"v": 1} | data).encode()).rstrip(b"=").decode()


def server_line(does: str = "ok", **more) -> str:
    """`does` is what the made-up server answers: it stands in its domain."""
    return _pack({"domain": f"{does}.example.org", "join": "0f" * 32,
                  "front": {"addr": f"pc.{does}.example.org:443", "cert_sha256": "0" * 64}} | more)


def invitation(**more) -> str:
    return server_line(**{
        "until": TODAY + 80000, "code": "a" * 22, "names": ["girni"], "bot": "4243:made-up-token-of-the-other-bot",
        "from": {"name": "girni", "host": "pc-g.ok.example.org", "root_pub": "p" * 40, "shared": False, "bot_id": 4243},
        "login": {"host": "pc-g.ok.example.org", "key": "k" * 40}} | more)


def values() -> dict:
    """What a person may type or paste, by name; the pages type `$name`."""
    token = {one: f"55{n}:made-up-token-{one}-0000000000" for n, one in enumerate(
        ("good", "unknown", "silent", "hook", "named", "foreign", "mercy", "laptop", "taken", "long", "refuses"), 10)}
    named = {"pc": {"host": "pc-lab.named.example.org"}}
    girni = {"name": "girni", "host": "pc-g.ok.example.org", "root_pub": "p" * 40, "bot_id": 4243}
    return {f"token-{one}": text for one, text in token.items()} | {
        f"line-{one}": server_line(one) for one in ("ok", "cert", "down", "offline", "limit", "full", "blocked", "none")} | {
        "line-named": server_line("named", **named), "line-runs": server_line("runs", pc={"host": "pc-x.runs.example.org"}),
        "invite": invitation(), "invite-ended": invitation(until=TODAY - 60), "invite-gone": invitation(
            bot=token["unknown"]), "invite-shared": invitation(**{"from": girni | {"shared": True}}),
        "invite-bare": _pack({"until": TODAY + 80000, "code": "a" * 22, "names": [], "from": girni | {"shared": False}}),
        "pin": "k3v9-pq7", "password": "a password long enough", "host": HOST}


class Outside:
    """Telegram, his server and the network. `tapped`: Start was tapped on the phone."""

    def __init__(self):
        self.tapped, self.sent, self.at, self.hooks = False, "", "", {"hook": "hooks.automation.example.com"}

    def _which(self, token: str) -> str:
        if token.startswith(("4242:", "4243:")):
            return "good"
        found = token.split("made-up-token-")
        if not line.TOKEN.fullmatch(token) or len(found) != 2 or "unknown" in token:
            raise telegram.Refused(401, "")
        if "silent" in token:
            raise telegram.Refused(0)
        return found[1].rsplit("-", 1)[0]

    def me(self, token):
        which = self._which(token)
        time.sleep(self.slow)
        long = which == "long"
        name = LONG_BOT if long else {"4242": "girni_pc_bot", "4243": "my_pcs_bot"}.get(token[:4], "studio_pc_bot")
        return {"id": int(token.partition(":")[0]), "username": name,
                "name": "The office PC on the second floor beside the window" if long else "My PCs"}

    def prove(self, token, owner, number):
        if owner == 999:
            raise telegram.Refused(403, "")
        self.sent = number

    def start_seen(self, token, nonce):
        return {"id": 7, "name": PEOPLE[7]} if self.tapped else None

    def link(self, addr, host, key, join, cert):
        self.at = addr.split(".")[1]
        if self.at in ("ok", "docketrun-server", "runs"):
            return {"state": "ok"}
        if self.at in ("cert", "down", "offline"):
            return {"state": "cert" if self.at == "cert" else "down"}
        return {"state": "refused", "why": self.at if self.at in ("limit", "full", "blocked") else ""}

    def config_of(self, host, verified=True):
        self.at = host.split(".")[-3] if host.count(".") > 1 else host
        return {"pc": "mercy"} if host in ("pc-m.example.org", "pc-x.runs.example.org") else None

    def put(self) -> None:
        """In the place of the modules that would reach out."""
        telegram.me, telegram.prove, telegram.start_seen = self.me, self.prove, self.start_seen
        telegram.webhook = lambda token: {"host": self.hooks.get(self._which(token)), "pending": 0}
        telegram.unhook = lambda token: self.hooks.clear()
        telegram.described = lambda token: self._which(token) == "named"
        telegram.foreign = lambda token: self._which(token) == "foreign"
        telegram.board = lambda token, owner: [PCS[self._which(token)]] if self._which(token) in PCS else []
        telegram.who = lambda token, owner: {"id": owner, "name": PEOPLE.get(owner, "")}
        reach.link, reach.config_of = self.link, self.config_of
        reach.is_front = lambda server, port=443, timeout=5: server == "pc.front.example.org"
        reach.online = lambda run=None: self.at != "offline"
        Probes.running = lambda probes: self.stops.copy()
        Probes.restart_planned = lambda probes: self.planned
        Probes.dns_left = lambda probes: self.dns.copy()

    stops: list = []
    dns: list = []
    planned = ""
    slow = 0.0                                      # seconds that Telegram takes
