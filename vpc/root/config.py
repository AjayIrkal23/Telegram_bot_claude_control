"""The settings of vpc-root (contracts 2): /etc/vpc/root.json and /etc/vpc/bot.env, and the test mode.

The test mode exists only for a process that is not root: a real vpc-root never looks at VPC_TEST."""
import fcntl
import json
import os
import pwd
import re
from pathlib import Path

from vpc.common import pcs
from vpc.common.protocol import APP_NAME as APP  # noqa: F401 - the name in every text that he sees (contracts 1)

CONFIG = "/etc/vpc/root.json"
CODE = "/opt/vpc"
TELEGRAM_KEY = "e7bf03a2fa4602af4580703d88dda5bb59f32ed8b02a56c187fe7d34caed242d"
TELEGRAM_API = "https://api.telegram.org"
_NUMBERS = {  # switch: (default, lowest, highest); a value outside is not taken
    "unlock_hours": (4, 1, 24), "idle_minutes": (15, 1, 1440), "danger_minutes": (0, 0, 1440),
    "pin_days_computer": (1, 1, 365), "pin_days_phone": (30, 1, 365), "bio_days": (30, 1, 365),
    "web_unused_days": (90, 1, 3650), "web_max_days": (365, 1, 3650), "max_browsers": (10, 0, 100)}
# how long a browser that signed in with the password may look: a value outside counts as the nearest end (contracts 2)
_CLAMPED = {"login_unused_days": (30, 1, 90), "login_max_days": (180, 1, 365)}


def switches(given: dict, shared: bool) -> dict:
    """Every switch with a value that makes sense; what does not falls back to the contract's, or to the stricter."""
    out = dict(given) if isinstance(given, dict) else {}
    for name, (default, low, high) in _NUMBERS.items():
        value = out.get(name, default)
        out[name] = value if type(value) is int and low <= value <= high else default
    for name, (default, low, high) in _CLAMPED.items():
        value = out.get(name, default)
        out[name] = min(max(value, low), high) if type(value) is int else default
    for name in ("screen_view_first", "screen_notice"):
        out[name] = out.get(name, shared) is not False
    out["updates"] = "allow" if out.get("updates", "allow") == "allow" else "list_only"
    return out


def lock_held(path) -> bool:
    """Whether another process holds this lock. Looked at, never made: the file is its owner's. Who may not open it
    sees no holder."""
    try:
        held = os.open(path, os.O_RDONLY | os.O_NOFOLLOW | os.O_CLOEXEC)
    except OSError:
        return False
    try:
        fcntl.flock(held, fcntl.LOCK_SH | fcntl.LOCK_NB)
    except OSError:
        return True
    finally:
        os.close(held)
    return False


def _token(folder: Path) -> str:
    """The bot's token, or "" when there is none that looks like one: messages are then left out."""
    try:
        found = re.search(r"^\s*(?:export\s+)?TELEGRAM_BOT_TOKEN\s*=\s*[\"']?(\d+:[A-Za-z0-9_-]+)[\"']?\s*$",
                          (folder / "bot.env").read_text(), re.M)
    except (OSError, ValueError):
        return ""
    return found[1] if found else ""


class Config:
    peer_bots = staticmethod(lambda: ())        # Core sets it: the bots of his other PCs also sign for Telegram (27.7)

    def __init__(self, data: dict, folder: Path, test: bool, path: Path | None = None):
        self.test, self.setup, self.path = test, folder, path or folder / "root.json"
        pcs.use(data, folder)
        self.pc, self.host = str(data["pc"]), str(data["host"])
        self.shared = data["shared"] is not False
        self.user, self.uid = str(data["user"]), int(data["uid"])
        self.gid = pwd.getpwuid(self.uid).pw_gid
        self.owner_ids = [int(i) for i in data["owner_ids"]]
        self.bot_ids = [int(i) for i in data["bot_ids"]]
        self._origins = [str(o) for o in data["origins"]]
        self.switches = switches(data.get("switches", {}), self.shared)
        self.token = _token(folder)
        if self.uid <= 0 or not (self.host and self.origins and self.owner_ids and self.bot_ids):
            raise ValueError("root.json: uid, host, origins, owner_ids and bot_ids must be set")
        given = data if test else {}            # none of the keys below exists for a real vpc-root
        state = given.get("state_dir")
        self.state_dir = Path(state) if test else Path("/var/lib/vpc")
        self.run_dir = self.state_dir / "run" if test else Path("/run/vpc")
        self.log_dir = self.state_dir / "log" if test else Path("/var/log/vpc")
        # held by a running setup (28.2): vpc-root looks at it, and never makes it
        self.setup_lock = self.state_dir / "vpc-setup.lock" if test else Path("/run/vpc-setup.lock")
        self.socket = given.get("root_socket", str(self.run_dir / "root.sock"))
        self.term_socket = str(self.state_dir / "term.sock") if test else "/run/vpc/term.sock"
        self.clock_file = given.get("clock")
        self.clock_synced = given.get("clock_synced", True) is not False
        self.telegram_key = given.get("tg_public_key", TELEGRAM_KEY)
        self.bot_api = given.get("bot_api", "" if test else TELEGRAM_API)
        self.push_api = given.get("push_api", "")          # a fake push service, for the area `push`
        self.record = given.get("exec") == "record"
        self.fixtures = Path(given["fixtures"]) if given.get("fixtures") else None
        self.code = None if test else Path(CODE)

    @property
    def origins(self) -> list[str]:
        """The pages that this PC accepts: with a list of PCs those of the list, which changes while we run."""
        return (pcs.origins() if pcs.listed(self.setup) else []) or self._origins

    def setup_runs(self) -> bool:
        """Whether a setup holds its lock (contracts 28.2)."""
        return lock_held(self.setup_lock)

    def old_bot_answers(self) -> bool:
        """After `--staging` and after `--bot-back` the bot of before reads the chat (contracts 28.6). Looked at for
        each message: the setup writes setup.json while we run."""
        try:
            found = json.loads((self.setup / "setup.json").read_text("utf-8"))
            return bool(found.get("staging") or found.get("bot_back"))
        except (OSError, ValueError, AttributeError):
            return False

    def reload(self) -> None:
        """root.json anew (the setup has changed the name, the sharing or the server). One that cannot be read
        changes nothing."""
        fresh = Config(json.loads(self.path.read_text()), self.setup, self.test, self.path)
        self.__dict__.update(fresh.__dict__)


def load() -> Config:
    test = os.geteuid() != 0 and os.environ.get("VPC_TEST") == "1"
    path = Path(os.environ["VPC_ROOT_CONFIG"] if test else CONFIG)
    return Config(json.loads(path.read_text()), path.parent, test, path)
