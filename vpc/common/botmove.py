"""What is left to do at Telegram, with the old token, when a PC gets another bot (contracts 27.7): the last message,
its entry off the list of the old bot (contracts 26.5), the menu button back to the commands."""
import asyncio
import hashlib
import http.client
import json
import urllib.error
import urllib.request
from pathlib import Path

from vpc.common.files.telegram import API

MACHINE = Path("/etc/machine-id")
WAIT = 15


def _call(api: str, token: str, method: str, body: dict):
    """The result of a method. Its errors name the step only: urllib keeps the address, and the token stands in it."""
    try:
        request = urllib.request.Request(f"{api}/bot{token}/{method}", json.dumps(body).encode(),
                                         {"Content-Type": "application/json"})
        with urllib.request.urlopen(request, timeout=WAIT) as answer:
            told = json.loads(answer.read(2**20))
        if told["ok"] is True:
            return told["result"]
    except (OSError, ValueError, KeyError, TypeError, http.client.HTTPException):     # the last: an answer broken off
        pass
    raise ConnectionError(method)


def _ours(row: dict, mine: str, name: str) -> bool:
    command = str(row.get("command"))
    if command == mine:
        return True
    try:
        return command.startswith("pc_") and json.loads(row["description"])["n"] == name
    except (ValueError, KeyError, TypeError):
        return False


def _off_the_list(api: str, token: str, owner: int, name: str) -> None:
    try:
        machine = MACHINE.read_text().strip()
    except OSError:
        machine = ""
    mine = f"pc_{hashlib.sha256(f'vpc pc{machine}'.encode()).hexdigest()[:8]}" if machine else ""
    where = {"scope": {"type": "chat", "chat_id": owner}, "language_code": "eo"}
    rows = _call(api, token, "getMyCommands", where)
    kept = [row for row in rows if not _ours(row, mine, name)]
    if len(kept) != len(rows):
        _call(api, token, "setMyCommands", {**where, "commands": kept})


async def leave(token: str, owner: int, me: str, text: str, api: str | None = None) -> list[str]:
    """`me`: the name of this PC. Returns a note for each step that did not work; none of them stops the others."""
    api = api or API
    steps = (
        ("The last message was not sent.",
         lambda: _call(api, token, "sendMessage", {"chat_id": owner, "text": text})),
        ("This PC stays on the list of the old bot.", lambda: _off_the_list(api, token, owner, me)),
        ("The menu button of the old chat stays as it was.",
         lambda: _call(api, token, "setChatMenuButton", {"chat_id": owner, "menu_button": {"type": "commands"}})),
    )
    notes = []
    for note, step in steps:
        try:
            await asyncio.to_thread(step)
        except ConnectionError:
            notes.append(note)
    return notes
