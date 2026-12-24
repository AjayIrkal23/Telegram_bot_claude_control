"""The settings of vpc-root (contracts 2): /etc/vpc/root.json and /etc/vpc/bot.env, and the test mode.

The test mode exists only for a process that is not root: a real vpc-root never looks at VPC_TEST."""
import json
import os
import pwd
import re
from pathlib import Path

from vpc.common.protocol import APP_NAME as APP  # noqa: F401 - the name in every text that he sees (contracts 1)

CONFIG = "/etc/vpc/root.json"
CODE = "/opt/vpc"
TELEGRAM_KEY = "e7bf03a2fa4602af4580703d88dda5bb59f32ed8b02a56c187fe7d34caed242d"
TELEGRAM_API = "https://api.telegram.org"
_NUMBERS = {  # switch: (default, lowest, highest); a value outside is not taken
    "unlock_hours": (4, 1, 24), "idle_minutes": (15, 1, 1440), "danger_minutes": (0, 0, 1440),
    "pin_days_computer": (1, 1, 365), "pin_days_phone": (30, 1, 365), "bio_days": (30, 1, 365),
    "web_unused_days": (90, 1, 3650), "web_max_days": (365, 1, 3650), "max_browsers": (10, 0, 100)}


def switches(given: dict, shared: bool) -> dict:
    """Every switch with a value that makes sense; what does not falls back to the contract's, or to the stricter."""
    out = dict(given) if isinstance(given, dict) else {}
    for name, (default, low, high) in _NUMBERS.items():
        value = out.get(name, default)
        out[name] = value if type(value) is int and low <= value <= high else default
    for name in ("screen_view_first", "screen_notice"):
        out[name] = out.get(name, shared) is not False
    out["updates"] = "allow" if out.get("updates", "allow") == "allow" else "list_only"
    return out


def _token(folder: Path) -> str:
    """The bot's token, or "" when there is none that looks like one: messages are then left out."""
    try:
        found = re.search(r"^\s*(?:export\s+)?TELEGRAM_BOT_TOKEN\s*=\s*[\"']?(\d+:[A-Za-z0-9_-]+)[\"']?\s*$",
                          (folder / "bot.env").read_text(), re.M)
    except (OSError, ValueError):
        return ""
    return found[1] if found else ""


class Config:
    def __init__(self, data: dict, folder: Path, test: bool):
        self.test = test
        self.pc, self.host = str(data["pc"]), str(data["host"])
        self.shared = data["shared"] is not False
        self.user, self.uid = str(data["user"]), int(data["uid"])
        self.gid = pwd.getpwuid(self.uid).pw_gid
        self.owner_ids = [int(i) for i in data["owner_ids"]]
        self.bot_ids = [int(i) for i in data["bot_ids"]]
        self.origins = [str(o) for o in data["origins"]]
        self.switches = switches(data.get("switches", {}), self.shared)
        self.token = _token(folder)
        if self.uid <= 0 or not (self.host and self.origins and self.owner_ids and self.bot_ids):
            raise ValueError("root.json: uid, host, origins, owner_ids and bot_ids must be set")
        given = data if test else {}            # none of the keys below exists for a real vpc-root
        state = given.get("state_dir")
        self.state_dir = Path(state) if test else Path("/var/lib/vpc")
        self.run_dir = self.state_dir / "run" if test else Path("/run/vpc")
        self.log_dir = self.state_dir / "log" if test else Path("/var/log/vpc")
        self.socket = given.get("root_socket", str(self.run_dir / "root.sock"))
        self.term_socket = str(self.state_dir / "term.sock") if test else "/run/vpc/term.sock"
        self.clock_file = given.get("clock")
        self.telegram_key = given.get("tg_public_key", TELEGRAM_KEY)
        self.bot_api = given.get("bot_api", "" if test else TELEGRAM_API)
        self.push_api = given.get("push_api", "")          # a fake push service, for the area `push`
        self.record = given.get("exec") == "record"
        self.fixtures = Path(given["fixtures"]) if given.get("fixtures") else None
        self.code = None if test else Path(CODE)


def load() -> Config:
    test = os.geteuid() != 0 and os.environ.get("VPC_TEST") == "1"
    path = Path(os.environ["VPC_ROOT_CONFIG"] if test else CONFIG)
    return Config(json.loads(path.read_text()), path.parent, test)
