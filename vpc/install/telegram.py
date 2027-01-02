"""What the setup asks of Telegram and sets there (contracts 28.4), over the client of vpc/common/files: the token stands
only in the address of a request, and no error that leaves that client or this module carries it."""
import hashlib
import json
import re
import time
from pathlib import Path
from urllib.parse import urlsplit

from vpc.common.files import telegram as api

from .line import TOKEN

LANG = "eo"                                     # the list of PCs on a bot (26.5): a language that nobody uses
NO_ANSWER = "Telegram does not answer from here. Some networks block it. Try again, or use another network."
# the commands that the bot itself sets (menu.py, vpc_menu.py); a test keeps both the same
COMMANDS = (("start", "Your PCs"), ("projects", "Projects"), ("sessions", "Running sessions"), ("guard", "Face Guard"))
APP_COMMANDS = (("status", "Docketrun Assist on your PCs"), ("lock", "Lock everything"))
ABOUT = "Your PCs in one chat: projects, Claude sessions, files and status. Only its owner can use it."
SHORT = "My PCs in one chat."
AGAIN = 4                                       # seconds between two looks at what waits
FOREIGN_WAIT = 8                                # how long another program has to show itself
_looked: dict[str, float] = {}


class Refused(Exception):
    """`code`: what Telegram answered (401, 403, 409 …), 0 when it did not answer."""

    def __init__(self, code: int, why: str = NO_ANSWER):
        super().__init__(why)
        self.code = code


def _call(token: str, method: str, args: dict | None = None, wait: float = 10, body: bytes | None = None,
          form: str = "application/json"):
    if not TOKEN.fullmatch(token or ""):        # it would end up in the text of an error of the address
        raise Refused(401, "Unauthorized")
    status, data = 0, b""
    try:
        status, data = api._request(token, "", method, wait, body or json.dumps(args or {}).encode(), form)
    except api.Trouble:
        status = 0
    if not status:
        raise Refused(0)                        # outside the `except`, so nothing of the old error comes along
    try:
        answer = json.loads(data)
    except ValueError:
        answer = None
    if not isinstance(answer, dict):
        raise Refused(0)
    if not answer.get("ok"):
        raise Refused(status, str(answer.get("description") or f"error {status}").replace(token, "…")[:200])
    return answer.get("result")


def _name(person: dict) -> str:
    return " ".join(str(person[key]) for key in ("first_name", "last_name") if person.get(key))


def me(token: str) -> dict:
    found = _call(token, "getMe")
    return {"id": found["id"], "username": found.get("username", ""), "name": _name(found)}


def webhook(token: str) -> dict:
    found = _call(token, "getWebhookInfo")
    url = found.get("url") or ""
    return {"host": (urlsplit(url).hostname or url) if url else None, "pending": found.get("pending_update_count", 0)}


def unhook(token: str) -> None:
    _call(token, "deleteWebhook")               # what waits stays


def described(token: str) -> bool:
    """Whether the bot already says something about itself that is not ours; that stays."""
    there = (_call(token, "getMyDescription") or {}).get("description")
    return bool(there) and there != ABOUT


def _scope(owner: int) -> dict:
    return {"scope": {"type": "chat", "chat_id": owner}, "language_code": LANG}


def _entry(row: dict) -> dict | None:
    if not row.get("command", "").startswith("pc_"):
        return None
    try:
        data = json.loads(row.get("description", ""))
    except ValueError:
        return None
    if not isinstance(data, dict) or not isinstance(data.get("n"), str) or not data["n"] or "gone" in data:
        return None
    return {"id": row["command"][3:], "name": data["n"], "host": str(data.get("h") or ""), "shared": bool(data.get("o")),
            "desktop": bool(data.get("d", 1))}


def board(token: str, owner: int) -> list[dict]:
    """The PCs on this bot; empty also when Telegram does not take such a list (400)."""
    try:
        rows = _call(token, "getMyCommands", _scope(owner))
    except Refused as error:
        if error.code == 400:
            return []
        raise
    return [found for row in rows or [] if (found := _entry(row))]


def foreign(token: str) -> bool:
    """Whether another program answers for this bot (an old installation that is not on the list)."""
    try:
        _call(token, "getUpdates", {"timeout": FOREIGN_WAIT}, wait=FOREIGN_WAIT + 7)
    except Refused as error:
        if error.code == 409:
            return True
        raise
    return False


def start_seen(token: str, nonce: str) -> dict | None:
    """Who sent `/start setup-<nonce>`, looked at without confirming anything, so a PC that listens loses nothing."""
    if not webhook(token)["pending"]:
        return None
    key = hashlib.sha256(token.encode()).hexdigest()
    if time.monotonic() - _looked.get(key, -AGAIN) < AGAIN:
        return None
    _looked[key] = time.monotonic()
    try:
        # shortcut: only the first 100 that wait are seen; reading further would confirm them. A bot with more unread
        # than that gets the number typed by hand, which the page offers after 60 s.
        updates = _call(token, "getUpdates", {"timeout": 0, "limit": 100})
    except Refused as error:
        if error.code == 409:                   # another PC is asking at this moment: the next look
            return None
        raise
    wanted = rf"/start(@\w+)? setup-{re.escape(nonce)}"
    for update in updates or []:
        message = update.get("message") or {}
        if (message.get("chat") or {}).get("type") == "private" and \
                re.fullmatch(wanted, str(message.get("text", "")).strip()):
            return {"id": message["from"]["id"], "name": _name(message["from"])}
    return None


def say(token: str, owner: int, text: str) -> None:
    _call(token, "sendMessage", {"chat_id": owner, "text": text})


def prove(token: str, owner: int, number: str) -> None:
    say(token, owner, f"Is this you? Enter {number} in the setup.")


def who(token: str, owner: int) -> dict:
    try:
        return {"id": owner, "name": _name(_call(token, "getChat", {"chat_id": owner}))}
    except Refused as error:
        if error.code not in (400, 403):
            raise
        return {"id": owner, "name": ""}


def _menu(token: str, owner: int, button: dict) -> None:
    _call(token, "setChatMenuButton", {"chat_id": owner, "menu_button": button})


def _web_app(host: str) -> dict:
    return {"type": "web_app", "text": "Assist", "web_app": {"url": f"https://{host}/tg/"}}


def dress(token: str, owner: int, host: str | None, picture: Path | None) -> list[str]:
    """What a program may set at Telegram. `picture` None: this PC gives the menu back (a removal). Answers what was
    there already and stayed."""
    if picture is None:
        _menu(token, owner, _web_app(host) if host else {"type": "default"})
        return []
    if not any(entry["host"] and entry["host"] != host for entry in board(token, owner)):
        # else the menu of the PC that listens stays as it is
        commands = COMMANDS + (APP_COMMANDS if host else ())
        _call(token, "setMyCommands", {"commands": [{"command": c, "description": d} for c, d in commands]})
        _menu(token, owner, _web_app(host) if host else {"type": "commands"})
    stayed = []
    for read, write, field, text in (("getMyDescription", "setMyDescription", "description", ABOUT),
                                     ("getMyShortDescription", "setMyShortDescription", "short_description", SHORT)):
        there = (_call(token, read) or {}).get(field)
        if not there:
            _call(token, write, {field: text})
        elif there != text:
            stayed.append(field)
    photos = _call(token, "getUserProfilePhotos", {"user_id": me(token)["id"], "limit": 1})
    if isinstance(photos, dict) and photos.get("total_count"):
        stayed.append("picture")
    else:                                       # Telegram takes no other form than a JPG
        body, form = api._form({"photo": json.dumps({"type": "static", "photo": "attach://picture"})},
                               [("picture", "logo.jpg", picture.read_bytes())])
        _call(token, "setMyProfilePhoto", body=body, form=form, wait=30)
    return stayed


def forget(token: str, owner: int, ident: str) -> None:
    """The entry of this PC leaves the list; a mark stays in its place, so that it is not written back (26.5)."""
    rows = _call(token, "getMyCommands", _scope(owner)) or []
    at = next((i for i, row in enumerate(rows) if row["command"] == f"pc_{ident}" and _entry(row)), None)
    if at is None:
        return
    mark = {"n": _entry(rows[at])["name"], "gone": int(time.time())}
    rows[at] = {"command": rows[at]["command"], "description": json.dumps(mark, ensure_ascii=False,
                                                                         separators=(",", ":"))}
    _call(token, "setMyCommands", _scope(owner) | {"commands": rows})
