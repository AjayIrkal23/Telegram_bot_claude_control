"""Whether a service of ours lives (contracts 28.6). The new bot is judged by its sign of life, alive.json; the two
services of the app by systemd."""
import json
import time
from pathlib import Path

NOT_STARTED = "The new bot did not start."
BY_HAND = "To start it: sudo systemctl enable --now claude-rc-bot."
NOT_RUNNING = f"The bot does not run. {BY_HAND}"
NO_TOKEN = "Telegram does not know this token any more."
NO_TELEGRAM = "Telegram does not answer from here. The bot tries again by itself."


def main_pid(sh, unit: str, user: bool = False) -> int:
    own = ["--user"] if user else []
    found = sh(["systemctl", *own, "show", "-p", "MainPID", "--value", unit]).stdout.strip()
    return int(found) if found.isdigit() else 0


def stays(sh, unit: str, user: bool, seconds: float, sleep=time.sleep) -> dict:
    """A service that is up now and still the same process a moment later."""
    pid = main_pid(sh, unit, user)
    sleep(min(seconds, 5))
    own = ["--user"] if user else []
    active = sh(["systemctl", *own, "is-active", unit]).stdout.strip() == "active"
    if active and pid and main_pid(sh, unit, user) == pid:
        return {"state": "works", "why": ""}
    return {"state": "fails", "why": f"{unit} does not run."}


def old(sh, found: dict | None) -> tuple[str, str] | None:
    """`--staging`, `--bot-back`: whether his unit (`found`, of `running_bot`) runs, asked of systemd alone, because an
    old program writes no sign of life and its log is not shown. None when no unit of his is there."""
    if not found or found["folder"].startswith("/opt/vpc"):
        return None
    if stays(sh, "claude-rc-bot", False, 0)["state"] == "works":
        return "works", ""
    return "fails", f"{BY_HAND} To look at it: sudo systemctl status claude-rc-bot"


def _alive(path: Path) -> dict:
    try:
        found = json.loads(path.read_text("utf-8"))
    except (OSError, ValueError):
        return {}
    return found if isinstance(found, dict) else {}


def bot(sh, alive: Path, reaches, seconds: float, sleep=time.sleep, clock=time.time, before=False) -> dict:
    """`restore`: the old bot has to come back. That is when the process has ended or changed, its token is refused,
    or the setup reaches Telegram and the bot does not. When neither reaches it, the new one stays.
    `before`: the look at the bot that has run for a while, so its sign is any of the last 60 s."""
    began, pid = clock(), main_pid(sh, "claude-rc-bot")
    while True:
        now, found = main_pid(sh, "claude-rc-bot"), _alive(alive)
        if not now or now != pid:
            return {"state": "fails", "why": NOT_STARTED, "restore": True}
        at = found.get("at", 0)
        mine = found.get("pid") == now and (before or at >= began - 10) and clock() - at <= 60
        if mine and found.get("state") == "token":
            return {"state": "fails", "why": NO_TOKEN, "restore": True}
        if mine and found.get("state") in ("ok", "foreign", "webhook"):     # it reaches Telegram, so it lives
            return {"state": "works", "why": ""}
        if clock() - began >= seconds:
            break
        sleep(2)
    if reaches():
        return {"state": "fails", "why": NOT_STARTED, "restore": True}
    return {"state": "waits", "why": NO_TELEGRAM}
