"""Files between the chat and this PC: out of Telegram into a folder, and from this PC into the chat (contracts 22.3 to 22.5).

Runs in the bot and as the program that the app starts from /opt/vpc: standard library and `vpc.common.files` only.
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


def settings(file: Path) -> dict[str, str]:
    """The bot's settings: the file that BOT_ENV names, else the installed one, else `file` beside the program (a working copy)."""
    installed = Path.home() / ".config/claude-rc-bot/bot.env"
    file = Path(os.environ.get("BOT_ENV") or (installed if installed.exists() else file))
    lines = file.read_text().splitlines() if file.exists() else ()
    return {key.strip(): value.strip().strip("\"'") for key, _, value in (line.partition("=") for line in lines)}


def _setting(name: str) -> str:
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


def _sound(found, *parts: str) -> list[dict]:
    """The entries that have these parts: a damaged one must not stop his files for good."""
    found = found.values() if isinstance(found, dict) else found if isinstance(found, list) else ()
    return [one for one in found if isinstance(one, dict) and one.keys() >= {*parts} and isinstance(one.get("id", ""), str)]


def went() -> list[dict]:
    """What went through the chat, the oldest first, as rows of the topic `transfers` (contracts 22.1)."""
    with _kept(BOOK) as book:
        return _sound(book.get("rows"), "dir", "folder", "name", "size")


def _note(book: dict, way: str, folder: str, name: str, size: int, began: float, **more) -> None:
    book["rows"] = [*_sound(book.get("rows")), {
        "id": secrets.token_hex(6), "dir": way, "name": shown(name), "folder": shown(folder), "size": size, "done": size, "state": "done",
        "via": "chat", "device": None, "started": int(began), "ended": int(time.time()), **more}][-200:]


def keep_files(chat: int, question: dict) -> None:
    """Files that wait for a folder, with all that another PC needs to go on with them. Newest twenty; of copies twenty for each PC (`origin`)."""
    with _kept(QUESTIONS) as kept:
        mine = {q["id"]: q for q in _sound(kept.get(str(chat)), "id", "files") if q["id"] != question["id"]} | {question["id"]: question}
        spare = [key for key, q in mine.items() if q.get("origin") == question.get("origin")][:-20]     # each PC pushes out its own only
        kept[str(chat)] = {key: q for key, q in mine.items() if key not in spare}


def kept_files(chat: int, question: str) -> dict | None:
    return next((q for of, q in questions() if of == chat and q["id"] == question), None)


def questions() -> list[tuple[int, dict]]:
    with _kept(QUESTIONS) as kept:
        return [(int(chat), q) for chat, mine in kept.items() if chat.removeprefix("-").isdecimal() for q in _sound(mine, "id", "files")]


# the folders
def downloads() -> Path:
    """The download folder as the desktop calls it; there need not be a desktop."""
    with suppress(OSError, ValueError):                 # ValueError: a file that is no UTF-8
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
    allowed.sort(key=lambda path: used.index(shown(path)) if shown(path) in used else len(used))
    return {FIRST: str(downloads() / "From Telegram"), **{hashlib.sha1(os.fsencode(path)).hexdigest()[:10]: path for path in allowed}}


def targets() -> list[dict]:
    """Each folder under the shortest end of its path that no other has."""
    parts = {key: Path(path).parts for key, path in folders().items()}

    def end(own: tuple) -> tuple:
        return next((own[-n:] for n in range(1, len(own)) if sum(one[-n:] == own[-n:] for one in set(parts.values())) == 1), own)
    return [{"key": key, "label": shown(str(Path(*end(own))))} for key, own in parts.items()]


# into this PC
def called(file: dict) -> str:
    """The name of a file; what comes without one, such as a photo, is called by its kind and time."""
    return file.get("name") or f"{CALLED.get(file.get('kind'), 'File')} {time.strftime('%Y-%m-%d %H.%M', time.localtime(file['at']))}"


def _here_already(book: dict, key: str, folder: str) -> dict | None:
    """The same file of the same message, asked for again because the first answer got lost."""
    row = next((row for row in _sound(book.get("rows"), "folder", "name", "size") if row.get("key") == key), None)
    return {part: row[part] for part in ("name", "folder", "size")} if row and os.path.lexists(os.path.join(folder, row["name"])) else None


def _room_for(book: dict, folder: str, size: int) -> dict:
    """The bytes of each hour of the last day, with these. Refused when they are too many or the disk is nearly full."""
    disk, hour = os.statvfs(folder), int(time.time() // 3600)
    if disk.f_bavail * disk.f_frsize - size < ROOM:
        raise Trouble(f"The disk of {pc_name()} is nearly full.")
    # an hour that has not come yet was noted while the clock was wrong: it must not count until the clock gets there
    noted = book["hours"] if isinstance(book.get("hours"), dict) else {}
    hours = {key: count for key, count in noted.items() if key.isdecimal() and hour - 24 < int(key) <= hour and isinstance(count, int)}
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
        if known := _here_already(book, key, folder):
            return known
        _room_for(book, folder, file.get("size") or 0)
    data, ending = telegram.fetch(_token(), file["file_id"])
    name = clean_name(file.get("name") or called(file) + ending)
    with _kept(BOOK, must=False) as book:           # held while it is saved, so that two at once cannot pass the limits together
        if known := _here_already(book, key, folder):
            return known
        hours = _room_for(book, folder, len(data))
        name = _save(folder, name, data)
        book["hours"] = hours
        _note(book, "up", folder, name, len(data), began, key=key)
    return {"name": shown(name), "folder": shown(folder), "size": len(data)}


def send_files(paths: list[str], chat: int | None = None) -> dict:
    """Out of this PC: posts files as documents, only to somebody who may use the bot. {"sent": how many, "too_large": names,
    "failed": names, "why": the last trouble with Telegram}."""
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
        with suppress(OSError), _kept(BOOK, must=False) as book:    # they have gone: without a book they are told as sent all the same
            for path, size in gone.items():
                _note(book, "down", os.path.dirname(path), os.path.basename(path), size, began)
    return {"sent": sent, "too_large": large, "failed": failed, "why": why}
