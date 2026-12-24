"""Files between the chat and this PC: out of Telegram into a folder, and from this PC into the chat (contracts 22.3 to 22.5).

Runs in the bot, as `python agent.py` through ssh, and as the program that the app starts from /opt/vpc: standard library and `vpc.common.files` only.
What a phone says about a file is not trusted: not its name, not its size.
"""
from __future__ import annotations

import fcntl
import hashlib
import json
import os
import platform
import re
import secrets
import time
from contextlib import contextmanager, suppress
from pathlib import Path

from vpc.common.files import Upload, telegram
from vpc.common.files.names import clean_name, free_name
from vpc.common.files.paths import errors, shown
from vpc.common.files.telegram import IN, LARGE, Trouble
from vpc.common.protocol import VpcError

ENV = Path(__file__).with_name(".env")
ALLOWED = Path.home() / ".local/state/vpc/chat-folders.json"   # written by the app alone (action chat.folder)
BOOK = Path.home() / ".cache/claude-rc-bot.went.json"          # what went through the chat, and how much each hour
QUESTIONS = Path.home() / ".cache/claude-rc-bot.files.json"    # files that he has sent and that have no folder yet
ROOM, A_DAY = 5 * 10**9, 2 * 10**9     # bytes that stay free on the disk; bytes that come in through the chat within a day
FIRST = "in"                           # the key of "From Telegram"
CALLED = {"photo": "Photo", "video": "Video", "video_note": "Video", "animation": "Video", "voice": "Voice", "audio": "Audio"}


# settings

def settings(file: Path) -> dict[str, str]:
    lines = file.read_text().splitlines() if file.exists() else ()
    return {key.strip(): value.strip().strip("\"'") for key, _, value in (line.partition("=") for line in lines)}


def _setting(name: str) -> str:
    """From the service or the app; a call through ssh has no settings and reads the .env beside this file."""
    return os.environ.get(name) or settings(ENV).get(name, "")


def pc_name() -> str:
    return _setting("PC_NAME") or platform.node()


def _token() -> str:
    if token := _setting("TELEGRAM_BOT_TOKEN"):
        return token
    raise Trouble(f"{pc_name()} does not have the token of the bot.")


# what is remembered

@contextmanager
def _kept(file: Path, must: bool = True):
    """The JSON object in `file`; what the caller changes in it is saved. One at a time, over all programs of this PC.
    must=False: when it cannot be saved (a full disk), what was done is done all the same."""
    file.parent.mkdir(parents=True, exist_ok=True)
    with open(file.with_suffix(".lock"), "w") as lock:
        fcntl.flock(lock, fcntl.LOCK_EX)
        try:
            data = json.loads(file.read_text())
        except (OSError, ValueError):
            data = {}
        data = data if isinstance(data, dict) else {}
        before = json.dumps(data)
        yield data
        if (now := json.dumps(data)) == before:
            return
        part = file.with_suffix(".tmp")
        try:
            with open(part, "w", opener=lambda path, flags: os.open(path, flags, 0o600)) as out:
                out.write(now)
            part.replace(file)
        except OSError:
            if must:
                raise


def went() -> list[dict]:
    """What went through the chat, the oldest first, as rows of the topic `transfers` (contracts 22.1)."""
    with _kept(BOOK) as book:
        return book.get("rows", [])


def _note(book: dict, way: str, folder: str, name: str, size: int, began: float, **more) -> None:
    book["rows"] = [*book.get("rows", []), {
        "id": secrets.token_hex(6), "dir": way, "name": shown(name), "folder": shown(folder), "size": size, "done": size, "state": "done",
        "via": "chat", "device": None, "started": int(began), "ended": int(time.time()), **more}][-200:]


def keep_files(chat: int, question: dict) -> None:
    """Files that wait for a folder, with all that the bot on another PC needs to go on with them. The newest twenty questions stay."""
    with _kept(QUESTIONS) as kept:
        mine = kept.get(str(chat), {})
        mine.pop(question["id"], None)
        kept[str(chat)] = dict([*mine.items(), (question["id"], question)][-20:])


def kept_files(chat: int, question: str) -> dict | None:
    with _kept(QUESTIONS) as kept:
        return kept.get(str(chat), {}).get(question)


def questions() -> list[tuple[int, dict]]:
    with _kept(QUESTIONS) as kept:
        return [(int(chat), question) for chat, mine in kept.items() for question in mine.values()]


# the folders

def downloads() -> Path:
    """The download folder as the desktop calls it; there need not be a desktop."""
    with suppress(OSError):
        found = re.search(r'^\s*XDG_DOWNLOAD_DIR="(\$HOME)?(/[^"]*)"', (Path.home() / ".config/user-dirs.dirs").read_text(), re.M)
        if found:
            return Path((str(Path.home()) if found[1] else "") + found[2])
    return Path.home() / "Downloads"


def fit(path: str) -> str | None:
    """The real path of a folder that files from the chat may be allowed into. None: it is not there, not his, or hidden. What lies in hidden
    folders is started or read by programs on their own: ~/.config/autostart, ~/.ssh, .git/hooks."""
    real = os.path.realpath(path)
    hidden = any(part.startswith(".") for part in Path(real).parts)
    return real if os.path.isdir(real) and os.access(real, os.W_OK | os.X_OK) and not hidden else None


def folders() -> dict[str, str]:
    """key -> folder: "From Telegram", then those that he has allowed in the app, the last used first. One that has become a link since is not
    the one that he has allowed."""
    allowed = []
    with suppress(OSError, ValueError, TypeError, KeyError):
        allowed = [path for path in json.loads(ALLOWED.read_text())["folders"] if fit(path) == path]
    used = [row["folder"] for row in reversed(went()) if row["dir"] == "up"]
    allowed.sort(key=lambda path: used.index(path) if path in used else len(used))
    return {FIRST: str(downloads() / "From Telegram"), **{hashlib.sha1(os.fsencode(path)).hexdigest()[:10]: path for path in allowed}}


def targets() -> list[dict]:
    found = folders()
    names = [Path(path).name for path in found.values()]
    return [{"key": key, "label": shown(name if names.count(name) == 1 else f"{Path(path).parent.name}/{name}")}
            for (key, path), name in zip(found.items(), names)]


# into this PC

def called(file: dict) -> str:
    """The name of a file; what comes without one, such as a photo, is called by its kind and time."""
    return file.get("name") or f"{CALLED.get(file.get('kind'), 'File')} {time.strftime('%Y-%m-%d %H.%M', time.localtime(file['at']))}"


def _here_already(book: dict, key: str) -> dict | None:
    """The same file of the same message, asked for again because the first answer got lost."""
    row = next((row for row in book.get("rows", []) if row.get("key") == key), None)
    return {part: row[part] for part in ("name", "folder", "size")} if row and os.path.lexists(f"{row['folder']}/{row['name']}") else None


def _room_for(book: dict, folder: str, size: int) -> dict:
    """The bytes of each hour of the last day, with these. Refused when they are too many or the disk is nearly full."""
    disk, hour = os.statvfs(folder), int(time.time() // 3600)
    if disk.f_bavail * disk.f_frsize - size < ROOM:
        raise Trouble(f"The disk of {pc_name()} is nearly full.")
    hours = {key: count for key, count in book.get("hours", {}).items() if int(key) > hour - 24}
    hours[str(hour)] = hours.get(str(hour), 0) + size
    if sum(hours.values()) > A_DAY:
        raise Trouble(f"{pc_name()} has taken 2 GB from the chat within a day. That is the most.")
    return hours


def _save(folder: str, name: str, data: bytes) -> str:
    """The name it got. Never over another file: Upload refuses that at its last step too, and then the next name is tried."""
    while True:
        part = None
        try:
            free = free_name(folder, name)
            part = Upload(folder, free, len(data), time.time_ns() // 1000)
            part.write(data)
            part.finish()
            return free
        except VpcError as e:
            if e.extra.get("reason") != "exists":
                raise
        finally:
            if part:
                part.close()
                with suppress(OSError):
                    os.unlink(os.path.join(folder, part.part))


def receive(file: dict, target: str) -> dict:
    """Fetches a file from Telegram into the folder with the key `target`. Nothing is written before all of it is here."""
    began, folder = time.time(), folders().get(target)
    if folder is None:
        raise Trouble(f"{pc_name()} takes no files from the chat in that folder.")
    if (file.get("size") or 0) > IN:
        raise Trouble(LARGE)
    if target == FIRST:
        with errors():
            os.makedirs(folder, exist_ok=True)
    key = hashlib.sha1(f"{file['file_id']}:{file.get('message')}:{target}".encode()).hexdigest()
    with _kept(BOOK) as book:
        if known := _here_already(book, key):
            return known
        _room_for(book, folder, file.get("size") or 0)
    data, ending = telegram.fetch(_token(), file["file_id"])
    name = clean_name(file.get("name") or called(file) + ending)
    with _kept(BOOK, must=False) as book:           # held while it is saved, so that two at once cannot pass the limits together
        if known := _here_already(book, key):
            return known
        hours = _room_for(book, folder, len(data))
        name = _save(folder, name, data)
        book["hours"] = hours
        _note(book, "up", folder, name, len(data), began, key=key)
    return {"name": shown(name), "folder": shown(folder), "size": len(data)}


# out of this PC

def send_files(paths: list[str], chat: int | None = None) -> dict:
    """Posts files as documents, only to somebody who may use the bot. {"sent": how many, "too_large": names, "failed": names, "why": the last
    trouble with Telegram}."""
    owners = [who for who in _setting("ALLOWED_USER_IDS").replace(" ", "").split(",") if who]
    to = str(chat if chat is not None else next(iter(owners), ""))
    if to not in owners:
        raise Trouble("Files of this PC go only into the chat of its owner.")
    token = _token()
    groups, large, failed = telegram.albums(paths)
    sent, why = 0, ""
    for group in groups:
        began, gone = time.time(), {}
        try:
            gone = telegram.post(token, to, group)
        except Trouble as e:
            why = str(e)
        failed += [shown(os.path.basename(path)) for path in group if path not in gone]
        sent += len(gone)
        with _kept(BOOK, must=False) as book:
            for path, size in gone.items():
                _note(book, "down", os.path.dirname(path), os.path.basename(path), size, began)
    return {"sent": sent, "too_large": large, "failed": failed, "why": why}
