"""How each line of the page 3.9 is tried. Every probe answers (state, why) with "works", "fails" or "waits"; none
keeps anything. It runs as root in the run, and as the user for the last steps of a run (calls_user: check)."""
import hashlib
import json
import os
import pwd
import re
import shutil
import socket
import subprocess
import tempfile
import time
from pathlib import Path

from . import botcheck, fileops, reach, telegram
from .facts_bot import pc_id, running_bot
from .screenprobe import screen

CERT = "Let's Encrypt has not answered yet. It is tried again by itself; the page works when the tick is here."
TAKEN = "Another service took the bot back ({})."
FOREIGN = "Another program is answering for this bot. Stop it, or make a new token in BotFather (/revoke)."
LIST = "The list of PCs could not be written. Names: sudo vpc setup --change name."


def _json(path: Path) -> dict:
    try:
        found = json.loads(path.read_text("utf-8"))
    except (OSError, ValueError):
        return {}
    return found if isinstance(found, dict) else {}


class Probes:
    def __init__(self, root: Path = Path("/"), run=subprocess.run, ask=None, popen=subprocess.Popen,
                 clock=time.time):
        self.root, self.run, self.popen, self.clock = Path(root), run, popen, clock
        self.setup = _json(self.root / "etc/vpc/setup.json")
        self.page_settings = _json(self.root / "etc/vpc/page.json")
        name = self.setup.get("user") or os.environ.get("SUDO_USER") or pwd.getpwuid(os.getuid()).pw_name
        entry = pwd.getpwnam(name)
        self.user, self.uid, self.home = entry.pw_name, entry.pw_uid, entry.pw_dir
        at_home = self.root / self.home.lstrip("/")
        self.agent = _json(at_home / ".config/vpc/agent.json")
        self.alive = at_home / ".local/state/claude-rc-bot/alive.json"
        self.account = at_home / ".local/state/vpc/certs/acme_account+url"    # the door keeps it with its certificate
        self._ask = ask
        self._linked: tuple[float, dict] | None = None

    # ---- what the probes stand on

    def sh(self, argv: list, timeout: float = 15):
        try:
            return self.run(argv, capture_output=True, text=True, errors="replace", timeout=timeout, check=False)
        except (OSError, subprocess.SubprocessError):
            return subprocess.CompletedProcess(argv, 1, "", "")

    def as_user(self, argv: list) -> list:
        if os.getuid() != 0 or self.uid == 0:
            return argv
        return ["runuser", "-u", self.user, "--", "env", f"HOME={self.home}", f"XDG_RUNTIME_DIR=/run/user/{self.uid}",
                f"DBUS_SESSION_BUS_ADDRESS=unix:path=/run/user/{self.uid}/bus", *argv]

    def ask(self, sock: str, message: dict) -> dict:
        if self._ask:
            return self._ask(sock, message)
        from vpc.root.cli import ask
        return ask(sock, message, 10)

    def admin(self, cmd: str) -> dict:
        try:
            answer = self.ask(str(self.root / "run/vpc/root.sock"), {"id": 1, "op": "admin", "cmd": cmd})
        except (OSError, ValueError):
            return {}
        return answer.get("data") or {} if answer.get("ok") else {}

    def agent_ask(self, cmd: str) -> dict:
        return self.ask(str(self.root / f"run/user/{self.uid}/vpc/ctl.sock"), {"cmd": cmd, "args": {}})

    def dns_left(self) -> list[dict]:
        """The two lines for the DNS of his domain (install.md 2), once there is an account and until they stand."""
        host = self.agent.get("host") or ""
        try:
            account = self.account.read_text().strip()
            address = socket.gethostbyname(self.agent["front"]["addr"].rsplit(":", 1)[0])
        except (OSError, KeyError, UnicodeError):
            return []
        if not host or not account or self.page_settings.get("caa"):
            return []
        name = host.partition(".")[0]
        lines = (f"{name}  A  {address}",
                 f'{name}  CAA  0 issue "letsencrypt.org; validationmethods=tls-alpn-01; accounturi={account}"')
        return [{"text": f"At your DNS, add both lines: {one}", "copy": one} for one in lines]

    def running(self) -> list[str]:
        """What an update would cut off (28.6). No answer: the app's agent does not run, so nothing of it does."""
        try:
            rows = (self.agent_ask("busy").get("ok") or {}).get("rows") or []
        except (OSError, ValueError):
            return []
        return [str(one) for one in rows]

    def restart_planned(self) -> str:
        """The sentence for a restart or power off that logind has planned; "" when none is."""
        from vpc.root.guard import SCHEDULED
        try:
            kind, usec = json.loads(self.sh(SCHEDULED, 5).stdout)["data"]
            at = usec / 1e6
        except (ValueError, KeyError, TypeError):
            return ""
        word = {"reboot": "restart", "soft-reboot": "restart", "kexec": "restart", "poweroff": "power off",
                "halt": "power off"}.get(kind)
        if not word or at <= self.clock():
            return ""
        return f"A {word} is planned at {time.strftime('%H:%M', time.localtime(at))}. Cancel it first."

    def token(self) -> str:
        bot, _ = running_bot(self.root, self.home)
        try:
            values = fileops.env_read(self.root / bot["env"].lstrip("/")) if bot else {}
        except (OSError, UnicodeError):
            return ""
        return values.get("TELEGRAM_BOT_TOKEN", "").strip().strip("\"'")

    # ---- the probes

    def bot(self) -> tuple[str, str]:
        def reaches() -> bool:
            try:
                telegram.me(self.token())
            except telegram.Refused:
                return False
            return True
        found = botcheck.bot(self.sh, self.alive, reaches, 0, before=True, clock=self.clock)
        if found["state"] != "works":
            down = self.sh(["systemctl", "is-active", "claude-rc-bot"]).stdout.strip() in ("inactive", "failed")
            return ("fails", botcheck.NOT_RUNNING) if down else (found["state"], found["why"])
        said = _json(self.alive).get("state")
        try:
            hook = telegram.webhook(self.token())["host"]
        except telegram.Refused as error:
            return ("fails", botcheck.NO_TOKEN) if error.code == 401 else ("waits", botcheck.NO_TELEGRAM)
        if hook or said == "webhook":
            return "fails", TAKEN.format(hook or "Telegram")
        return ("fails", FOREIGN) if said == "foreign" else ("works", "")

    def old_bot(self) -> tuple[str, str] | None:
        """His unit where ours would be, and whether it runs (`botcheck.old`)."""
        return botcheck.old(self.sh, running_bot(self.root, self.home)[0])

    def listed(self) -> tuple[list[str], bool]:
        """(names of the other PCs on the bot, whether this one is on the list)."""
        values = fileops.env_read(self.root / self.home.lstrip("/") / ".config/claude-rc-bot/bot.env")
        owner = re.search(r"\d+", values.get("ALLOWED_USER_IDS", ""))
        if not owner:
            return [], True
        rows = telegram.board(self.token(), int(owner[0]))
        mine = pc_id(self.root)
        return [one["name"] for one in rows if one["id"] != mine], any(one["id"] == mine for one in rows)

    def _service(self, unit: str, user: bool) -> tuple[str, str]:
        own = ["--user"] if user else []
        show = ["systemctl", *own, "is-active", unit]
        if self.sh(self.as_user(show) if user else show).stdout.strip() == "active":
            return "works", ""
        log = ["journalctl", *own, "-u", unit, "-n", "1", "-o", "cat", "--no-pager"]
        last = self.sh(self.as_user(log) if user else log).stdout.strip().splitlines()
        return "fails", (last[-1] if last else f"{unit} does not run.")[:200]

    def root_service(self) -> tuple[str, str]:
        return self._service("vpc-root", False)

    def agent_service(self) -> tuple[str, str]:
        state, why = self._service("vpc-agent", True)
        if state != "works":
            return state, why
        try:
            self.agent_ask("page")
        except (OSError, ValueError):
            return "fails", "The service of your user does not answer."
        return "works", ""

    def front(self) -> tuple[str, str]:
        try:
            page = self.agent_ask("page")
        except (OSError, ValueError):
            page = {}
        if (page.get("ok") or {}).get("up"):
            return "works", ""
        front = self.agent.get("front") or {}
        if not front.get("addr"):
            return "fails", "The server is not set."
        if not self._linked or self.clock() - self._linked[0] > 30:      # one look, not one every two seconds
            found = reach.link(front["addr"], self.agent.get("host", ""), front.get("key", ""), front.get("join", ""),
                               front.get("cert_sha256", ""))
            self._linked = (self.clock(), found)
        found = self._linked[1]
        if found["state"] == "ok":
            return "waits", "Your server takes this PC; the service of your user has no link yet."
        if found["state"] == "cert":
            return "fails", reach.OTHER
        if found["state"] == "down":
            return "fails", reach.DOWN.format(front["addr"].rpartition(":")[0])
        return "fails", reach.REFUSED[found["why"]]

    def cert(self) -> tuple[str, str]:
        status, body = reach.get(self.agent.get("host", ""), "/healthz", verified=not self.setup.get("staging"))
        return ("works", "") if status == 200 and body.strip() == b"ok" else ("fails", CERT)

    def screen(self) -> tuple[str, str]:
        return screen(self)

    def page(self) -> tuple[str, str]:
        host, staging = self.agent.get("host", ""), bool(self.setup.get("staging"))
        config = reach.config_of(host, verified=not staging)
        if not config:
            return "fails", "The page does not answer."
        build = self.setup.get("build")
        if config.get("build") != build:
            return "fails", f"The page is of version {config.get('build')}, not {build}."
        chrome = next((str(found) for name in ("usr/bin/google-chrome", "usr/bin/chromium")
                       if (found := self.root / name).is_file() and b"snap" not in found.read_bytes()[:200]), None)
        return self._started(chrome, host, staging) if chrome else self._sums(host, staging)

    def _started(self, chrome: str, host: str, staging: bool) -> tuple[str, str]:
        """The page sets `data-started` when the app stands. In a unit of its own, so that nothing of it stays."""
        cache = self.root / self.home.lstrip("/") / ".cache"
        profile = Path(tempfile.mkdtemp(prefix="vpc-check-", dir=cache if cache.is_dir() else None))
        try:
            if os.getuid() == 0:
                shutil.chown(profile, self.user)
            argv = ["systemd-run", "--user", "--wait", "--pipe", "--collect", "--quiet", chrome, "--headless=new",
                    f"--user-data-dir={profile}", "--virtual-time-budget=15000", "--dump-dom",
                    *(["--ignore-certificate-errors"] if staging else []), f"https://{host}/"]
            found = self.sh(self.as_user(argv), 60).stdout
        finally:
            shutil.rmtree(profile, ignore_errors=True)
        return ("works", "") if "data-started" in found else ("fails", "The page loads but does not start.")

    def _sums(self, host: str, staging: bool) -> tuple[str, str]:
        files = _json(self.root / "opt/vpc/release.json").get("files") or {}
        status, index = reach.get(host, "/", verified=not staging)
        named = re.findall(rb"(?:src|href)=\"/?([^\"?#]+\.(?:js|css))\"", index) if status == 200 else []
        if not named:
            return "fails", "The page does not name its scripts."
        for name in (one.decode("utf-8", "replace") for one in named):
            status, body = reach.get(host, f"/{name}", verified=not staging)
            if status != 200 or hashlib.sha256(body).hexdigest() != files.get(f"web/{name}"):
                return "fails", f"The page is not the one of this version: {name}."
        return "works", ""
