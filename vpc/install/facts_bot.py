"""The part of facts() about the bot of this PC: the one that runs already, what a PC that is set up was answered, and
who else is on its bot. The token is read here and never leaves."""
import hashlib
import json
import re
import shlex
import sqlite3
from contextlib import closing
from pathlib import Path

from . import fileops

UNIT = "etc/systemd/system/claude-rc-bot.service"


def _values(path: Path) -> dict:
    """A .env as the bot reads it: quotes around a value are not part of it."""
    try:
        found = fileops.env_read(path)
    except (OSError, UnicodeError):
        return {}
    return {key: value.strip().strip("\"'") for key, value in found.items()}


def _says(values: dict, home: str) -> dict:
    owners = [int(one) for one in re.findall(r"\d+", values.get("ALLOWED_USER_IDS", ""))]
    number = values.get("TELEGRAM_BOT_TOKEN", "").partition(":")[0]
    folders = [re.sub(r"^~(?=/|$)", home, one) for one in values.get("PROJECTS_ROOT", "").split(":") if one]
    return {"name": values.get("PC_NAME") or None, "folders": folders, "owners": owners,
            "bot_id": int(number) if number.isdigit() else None}


def running_bot(root: Path, home: str) -> tuple[dict | None, dict | None]:
    """({"folder", "unit", "env"}, what its settings say without the token), or (None, None)."""
    try:
        text = (root / UNIT).read_text("utf-8", "replace")
    except OSError:
        return None, None
    told = {}
    for line in text.splitlines():
        key, _, value = line.strip().partition("=")
        if key in ("WorkingDirectory", "EnvironmentFile") and value:
            told[key] = (shlex.split(value.removeprefix("-")) or [""])[0]
    folder = told.get("WorkingDirectory", "")
    env = told.get("EnvironmentFile") or (f"{folder}/.env" if folder else "")
    # his unit counts with or without a folder, to be kept and given back; an empty one is masked and runs nothing
    if not folder and (not text.strip() or "/opt/vpc" in text):
        return None, None
    values = _values(root / env.lstrip("/"))
    found = {"folder": folder, "unit": "claude-rc-bot.service", "env": env}
    return found, _says(values, home) if values.get("TELEGRAM_BOT_TOKEN") else None


def unit_state(said) -> dict:
    """The bot of his unit as it is now; `said(word)`: what `systemctl is-<word>` answers. One that systemd is just
    starting again (no network yet) is not switched off."""
    return {"enabled": said("enabled") == "enabled", "active": said("active") in ("active", "activating", "reloading")}


def noted(kept: dict, now: dict) -> dict | None:
    """What the old bot had when a run could not give it back (checked.note_old_bot), while what that run left is
    unchanged: what he has switched since is his word. A note of a build that noted nothing left counts."""
    return kept.get("old_bot_was") if kept.get("old_bot_left", now) == now else None


def _json(path: Path) -> dict:
    try:
        found = json.loads(path.read_text("utf-8"))
    except (OSError, ValueError):
        return {}
    return found if isinstance(found, dict) else {}


def installed_answers(root: Path, home: str, says: dict | None) -> dict:
    """What a PC that is set up was answered, without a secret; a change begins with these values."""
    at = root / home.lstrip("/")
    values = _values(at / ".config/claude-rc-bot/bot.env")
    ours = _says(values, home)
    setup, page = _json(root / "etc/vpc/setup.json"), _json(root / "etc/vpc/page.json")
    agent = _json(at / ".config/vpc/agent.json")
    shared = setup.get("shared")
    return {
        "name": setup.get("name") or ours["name"] or (says or {}).get("name"),
        "shared": shared if isinstance(shared, dict) else {"who": "no"},
        "folders": agent.get("projects_roots") or ours["folders"],
        "owner": ours["owners"][0] if ours["owners"] else None,
        "bot_id": ours["bot_id"], "bot_username": page.get("bot") or None, "caa": bool(page.get("caa")),
    }


def pc_id(root: Path) -> str:
    """The entry of this PC on the list of its bot (26.5)."""
    try:
        machine = (root / "etc/machine-id").read_text("utf-8").strip()
    except OSError:
        machine = ""
    return hashlib.sha256(f"vpc pc{machine}".encode()).hexdigest()[:8]


def _note(root: Path, home: str, key: str) -> str:
    """A note of the book of the bot here, "" when there is none; reading it needs no network."""
    book = root / home.lstrip("/") / ".local/state/claude-rc-bot/book.sqlite"
    if not book.is_file():
        return ""
    try:
        with closing(sqlite3.connect(f"file:{book}?mode=ro", uri=True, timeout=2)) as db:
            row = db.execute("SELECT value FROM note WHERE key=?", (key,)).fetchone()
    except sqlite3.Error:
        return ""
    return str(row[0]) if row else ""


def off_at(root: Path, home: str) -> int:
    """When the mark was made that took this PC off the list (27.8), 0 for none."""
    found = _note(root, home, "off")
    return int(found) if found.isdigit() else 0


def others_on_bot(root: Path, home: str) -> bool:
    """Whether another PC is on the list of this bot, as the bot here saw it last."""
    try:
        rows = json.loads(_note(root, home, "board") or "[]")
        mine = f"pc_{pc_id(root)}"
        return any(one["command"].startswith("pc_") and one["command"] != mine
                   and "gone" not in json.loads(one["description"]) for one in rows)
    except (ValueError, KeyError, TypeError):
        return False
