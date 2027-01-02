"""Files over Telegram's Bot API: fetch one, post an album (contracts 22.4, 22.5). Standard library only.

The token stands in the address of every request, and urllib and http.client keep that address in their errors. So none
of them leaves `_request`, also not as the cause of another one, and the only line in a log names the class of one."""
import json
import logging
import os
import secrets
import stat
import time
import urllib.error
import urllib.parse
import urllib.request
from contextlib import suppress

from .paths import shown

API = os.environ.get("TELEGRAM_API") or "https://api.telegram.org"      # another one only in tests
IN, OUT, ALBUM = 20 * 2**20, 50_000_000, 10     # bytes of a file that a bot may fetch, and of a message; files in one
STALL, FETCH, POST = 30, 240, 600               # seconds: without a byte, for a whole file, for a whole album
LARGE = "It is larger than 20 MB, the most that Telegram gives a bot."


class Trouble(Exception):
    """One sentence for him."""


def _request(token: str, kind: str, what: str, wait: float, body: bytes | None = None,
             form: str = "application/json") -> tuple[int, bytes]:
    """(status, answer). The new error is raised outside the `except`: inside, it would carry the old one with it."""
    data, refusal, why = bytearray(), None, ""
    until = time.monotonic() + wait
    try:
        request = urllib.request.Request(f"{API}{kind}/bot{token}/{what}", body, {"Content-Type": form} if body else {})
        with urllib.request.urlopen(request, timeout=STALL if body is None else wait) as answer:
            length = answer.headers.get("Content-Length")
            while piece := answer.read1(65536):      # read() would wait for all of them, past the time
                data += piece
                if len(data) > IN or time.monotonic() > until:
                    why = "too much" if len(data) > IN else "too slow"
                    break
            if not why and length and int(length) != len(data):
                why = "cut off"
            if not why:
                return answer.status, bytes(data)
    except urllib.error.HTTPError as error:
        refusal = error
    except Exception as error:                  # also what http.client says about an address it does not like
        reason = getattr(error, "reason", None)
        why = type(reason if isinstance(reason, Exception) else error).__name__
    if refusal is not None:
        with suppress(Exception):
            while len(data) < 65536 and time.monotonic() < until and (piece := refusal.read1(65536)):
                data += piece
        refusal.close()
        return refusal.code, bytes(data)
    if why == "too much":
        raise Trouble(LARGE)
    if why not in ("too slow", "cut off"):      # a class of Python, some in small letters: for the journal, not him
        logging.getLogger("vpc.files").warning("Telegram: %s", why)
        if why == "TimeoutError":
            raise Trouble("Telegram did not answer in time.")
        raise Trouble("The line to Telegram broke.")
    raise Trouble(f"The line to Telegram broke ({why}).")


def _call(token: str, method: str, body: bytes, form: str = "application/json", wait: float = STALL):
    """The result of a method. Asked again only when Telegram itself has said that it did nothing yet."""
    for again in (True, False):
        status, data = _request(token, "", method, wait, body, form)
        try:
            answer = json.loads(data)
        except ValueError:
            answer = None
        answer = answer if isinstance(answer, dict) else {}
        if answer.get("ok"):
            return answer.get("result")
        pause = (answer.get("parameters") or {}).get("retry_after")
        if not again or not isinstance(pause, int) or pause > STALL:
            break
        time.sleep(pause)
    said = str(answer.get("description") or f"error {status}").replace(token, "…")[:200]
    raise Trouble(LARGE if "file is too big" in said else f"Telegram said no: {said}")


def fetch(token: str, file_id: str) -> tuple[bytes, str]:
    """The bytes of a file, and the ending that Telegram gives it."""
    found = _call(token, "getFile", json.dumps({"file_id": file_id}).encode()) or {}
    path, size = str(found.get("file_path") or ""), found.get("file_size")
    if not path or (size or 0) > IN:
        raise Trouble(LARGE)
    status, data = _request(token, "/file", urllib.parse.quote(path), FETCH)
    if status != 200 or (size is not None and size != len(data)):
        raise Trouble(f"Telegram did not hand it over whole (answer {status}).")
    return data, os.path.splitext(path)[1]


def albums(paths: list[str]) -> tuple[list[list[str]], list[str], list[str]]:
    """(the files of each message, names of those that are too large, names of those that cannot go)."""
    groups, large, failed, total = [], [], [], 0
    for path in paths:
        name = shown(os.path.basename(path))
        try:
            found = os.lstat(path)
        except OSError:
            found = None
        if found is None or not stat.S_ISREG(found.st_mode):
            failed.append(name)
        elif not found.st_size:                 # Telegram refuses the whole album for it
            failed.append(f"{name} (empty)")
        elif found.st_size > OUT:
            large.append(name)
        else:
            if not groups or len(groups[-1]) == ALBUM or total + found.st_size > OUT:
                groups.append([])
                total = 0
            groups[-1].append(path)
            total += found.st_size
    return groups, large, failed


def _content(path: str) -> bytes:
    with open(os.open(path, os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK | os.O_CLOEXEC), "rb") as file:
        found = os.fstat(file.fileno())
        if not stat.S_ISREG(found.st_mode) or not 0 < found.st_size <= OUT:
            raise OSError("not a file that can go")
        return file.read(found.st_size)


def _form(fields: dict[str, str], files: list[tuple[str, str, bytes]]) -> tuple[bytes, str]:
    mark, out = secrets.token_hex(16), []
    for name, value in fields.items():
        out.append(f'--{mark}\r\nContent-Disposition: form-data; name="{name}"\r\n\r\n{value}\r\n'.encode())
    for field, name, data in files:
        name = name.replace('"', "%22").replace("\r", "%0D").replace("\n", "%0A")
        out += [f'--{mark}\r\nContent-Disposition: form-data; name="{field}"; filename="{name}"\r\n'
                "Content-Type: application/octet-stream\r\n\r\n".encode(), data, b"\r\n"]
    return b"".join([*out, f"--{mark}--\r\n".encode()]), f"multipart/form-data; boundary={mark}"


def post(token: str, chat: str, group: list[str]) -> dict[str, int]:
    """One message with these files, as documents. {path: its bytes} of those that went: one may be gone by now."""
    files, went = [], {}
    for path in group:
        with suppress(OSError):
            files.append((f"f{len(files)}", shown(os.path.basename(path)), _content(path)))
            went[path] = len(files[-1][2])
    if len(files) == 1:
        fields = {"chat_id": chat, "document": "attach://f0", "disable_content_type_detection": "true"}
        _call(token, "sendDocument", *_form(fields, files), POST)
    elif files:
        media = json.dumps([{"type": "document", "media": f"attach://{field}"} for field, _, _ in files])
        _call(token, "sendMediaGroup", *_form({"chat_id": chat, "media": media}, files), POST)
    return went
