"""Who a request belongs to, and whether it changes something (contracts 26.1): pure functions of one update."""
from __future__ import annotations

import re

from telegram import Update

import account
import ui

# one row for each kind of button: whose it is. test_whose.py reads ROUTES of bot.py against these two
OF_A_PC = frozenset("m l f p r n c ss s o x y cl a al sq so g gl gd fq ft fx fl fo fm fc fs "
                    "vs vq vr vd vdp vx vy vb vbd vc vcd vl vk vo vz xr".split())
OF_NOBODY = frozenset("h k z va xq xf".split())          # in xq and xf the tag only says whom they speak about
WORDS = {"y": "Stop a session", "so": "Stop the sessions of the old account", "cl": "Clear ended sessions", "n": "Start a session",
         "c": "Resume a chat", "al": "Switch the Claude account", "gl": "Log in to GitHub", "ft": "Save the files",
         "fs": "Send files to the chat", "vr": "Run a speed test", "vy": "Remove a device", "vbd": "Remove all browsers",
         "vcd": "Close the browser door", "vk": "Lock", "vz": "Turn Docketrun Assist off", "xf": "Take a PC off the list"}
OF_THE_APP = {"lock": "Lock", "deny": "Deny a web login", "remove": "Remove a device", "notme": "Not me",
              "loginoff": "Switch the web login off", "closedoor": "Close the browser door"}
OF_GUARD = {"lock": "Lock the screen", "unlock": "Unlock the screen", "ok": "Learn a face", "no": "Forget a face"}
TOKEN = re.compile(r"\d{5,}:[A-Za-z0-9_-]{30,}")


def _data(update: Update) -> list[str] | None:
    query = update.callback_query
    return (query.data or "").split(":") if query else None


def _text(update: Update) -> str:
    return (update.message.text or "") if update.message else ""


def command(update: Update) -> str | None:
    text = _text(update)
    return text.split()[0][1:].split("@")[0].lower() if text.startswith("/") else None


def allowed(update: Update) -> bool:
    """From one of the allowed, in a private chat."""
    user, chat = update.effective_user, update.effective_chat
    return bool(user and user.id in ui.ALLOWED and chat and chat.type == "private")


def nonce(update: Update) -> str | None:
    """Of `/start setup-<nonce>`: an installer waits for it."""
    found = re.fullmatch(r"/start(?:@\w+)? setup-([A-Za-z0-9_-]{1,64})", _text(update).strip())
    return found[1] if found else None


def whose(update: Update, guard: str | None) -> str | None:
    """The tag of a PC; None: nobody's; "setup": an installer waits for it. `guard`: the tag of the PC with Face Guard."""
    if not allowed(update):
        return None
    if parts := _data(update):
        if parts[0] == "fg":
            return guard
        if parts[0] == "vpc":
            return parts[2] if len(parts) > 2 and parts[1] != "lock" else None      # a lock never waits
        return (parts[1] or None) if len(parts) > 1 and parts[0] not in OF_NOBODY else None
    if command(update) == "guard":
        return guard
    return "setup" if nonce(update) else None


def changes(update: Update, login_waits: bool = False) -> str | None:
    """The words for what it does, None: it only looks. login_waits: a login of the chat waits for a typed step."""
    if parts := _data(update):
        verb = parts[1] if len(parts) > 1 else ""
        return OF_THE_APP.get(verb) if parts[0] == "vpc" else OF_GUARD.get(verb) if parts[0] == "fg" else WORDS.get(parts[0])
    return "A step of a login" if login_waits and _text(update) and not command(update) else None


def secret(update: Update) -> bool:
    """A bot token, or a line that begins with `vpc1.` (a line of the server, an invitation): never quoted and never kept."""
    message = update.message
    text = (message.text or message.caption or "") if message else ""
    return bool(TOKEN.search(text)) or text.lstrip().startswith("vpc1.")


def code_word(update: Update) -> bool:
    """A word that looks like the code of a Claude login."""
    return bool(account.CODE_RE.fullmatch(_text(update).strip()))
