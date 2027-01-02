"""What `vpc status` reads beside vpc-root: a setup that was broken off, the links of the agent, why the server refuses
this PC, the key that the server takes for a name given by hand, and the lines that are still missing in his DNS."""
import hashlib
import importlib
import json
import os
import pwd
import socket
import subprocess
from pathlib import Path

from vpc.root import config as settings

SETUP_STATE = Path("/var/lib/vpc-setup")        # contracts 28: the journal of a run that has not ended, and state.json
SETUP_LOCK = Path("/run/vpc-setup.lock")        # held while a run goes on


class Refused(Exception):
    pass


def _goes_on(state: str) -> bool:
    if os.geteuid() == 0:                       # only root can try the lock
        return settings.lock_held(SETUP_LOCK)
    if state == "broken":                       # the unit stays up for its window after a run that stopped
        return False
    done = subprocess.run(["/usr/bin/systemctl", "is-active", "vpc-setup"], capture_output=True, text=True, check=False)
    return done.stdout.strip() == "active"


def broken_setup() -> str:
    """What was broken off and how it is ended (contracts 28), "" when nothing was."""
    if not os.path.exists(SETUP_STATE / "journal"):     # everybody sees that it is there, only root reads it
        return ""
    try:
        found = json.loads((SETUP_STATE / "state.json").read_text("utf-8"))
        found = found if isinstance(found, dict) else {}
    except (OSError, ValueError):
        found = {}
    if _goes_on(found.get("state")):
        return ""
    removal, back = found.get("kind") == "remove", found.get("direction") == "back"
    press = '"Finish removing"' if removal else '"Finish putting back"' if back else '"Go on" or "Put everything back"'
    step = f" at step {found['step']} of {found['of']}, '{found['say']}'" if found.get("say") else ""
    return f"The {'removal' if removal else 'setup'} was broken off{step}.\n  Run sudo vpc setup, then {press}"


def _setup(name: str):
    """A module of the setup: `vpc.install` in the source tree, `install` beside vpc/ in /opt/vpc."""
    try:
        return importlib.import_module(f"vpc.install.{name}")
    except ModuleNotFoundError:
        return importlib.import_module(f"install.{name}")


def ask(path: str, message: dict, timeout: float = 30) -> dict:
    """One line there, one line back."""
    with socket.socket(socket.AF_UNIX) as conn:
        conn.settimeout(timeout)
        conn.connect(path)
        conn.sendall(json.dumps(message).encode() + b"\n")
        with conn.makefile("rb") as answers:
            return json.loads(answers.readline(8 << 20) or b"{}")


def agent_user() -> int:
    """The user whose agent runs: from the settings for root, else whoever calls."""
    return settings.load().uid if os.geteuid() == 0 else os.getuid()


def links() -> str:
    """The agent knows them; without it there are none."""
    uid = agent_user()
    folder = os.environ.get("XDG_RUNTIME_DIR") if uid == os.getuid() else None
    try:
        answer = ask(f"{folder or f'/run/user/{uid}'}/vpc/ctl.sock", {"cmd": "status", "args": {}}, 15)
        found, why = str(int(answer["ok"]["links"])), answer["ok"].get("why")
    except (OSError, ValueError, KeyError, TypeError, AttributeError):
        return "unknown, vpc-agent does not answer"
    if not why:
        return found
    words = _setup("reach").REFUSED            # late: the setup's words, of no use to the other commands
    return f"{found}. {words.get(why, words[''])}"


def front() -> str:
    """What the server's keys.py takes for a name that was given by hand: the hash of the front key, never the key."""
    test = os.environ.get("VPC_TEST") == "1" and os.geteuid() != 0
    path = os.environ.get("VPC_AGENT_CONFIG") if test else None
    try:
        with open(path or f"{pwd.getpwuid(agent_user()).pw_dir}/.config/vpc/agent.json", encoding="utf-8") as file:
            found = json.load(file)
        return f"{found['host']}={hashlib.sha256(found['front']['key'].encode()).hexdigest()}"
    except (OSError, ValueError, KeyError, TypeError, AttributeError):
        raise Refused("This PC has no key of its own for the server.") from None


def dns() -> list[str]:
    """The two lines for the DNS of his domain while they are missing (install.md 2), as the end page of the setup
    gives them: none after `--staging`, whose account is that of the test directory. A CAA entry that names it would
    block the real certificate."""
    probes = _setup("probes")
    try:
        found = probes.Probes()
        return [] if found.setup.get("staging") else [one["copy"] for one in found.dns_left()]
    except (OSError, KeyError, TypeError, AttributeError, ValueError):
        return []                               # settings that cannot be read: the rest of the status still counts
