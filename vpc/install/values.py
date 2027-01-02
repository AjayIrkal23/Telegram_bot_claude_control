"""The values that can be judged on this PC alone (contracts 28.3)."""
import os
import re
import stat
from pathlib import Path

from vpc.common import passwords
from vpc.common.protocol import VpcError
from vpc.root.auth import peername
from vpc.root.auth import pin as pins

from . import line
from .answer import error, note, ok
from .questions import RESERVED, SHARED_PASSWORD, SHARED_PIN, has_pin, invitation, shared_of

STILL_NAMED = " When the old one is off the list, make a new invitation: this one still names it."


def name(value, answers: dict, facts: dict) -> dict:
    if not isinstance(value, str) or not line.NAME.fullmatch(value):
        return error("1 to 20 characters: small letters, digits, -. It begins with a letter.")
    if value in RESERVED:
        return error("setup, all and both mean something else here. Take another name.")
    invited = (invitation(answers) or {}).get("names", ())
    taken = {*invited, *(one.get("name") for one in (facts.get("peers") or {}).values())}
    own = (facts.get("kept") or {}).get("name") or (facts.get("answers") or {}).get("name")
    if value in taken and value != own:
        return error(peername.called(value) + (STILL_NAMED if value in invited else ""))
    return ok()


def shared(value, answers: dict, facts: dict) -> dict:
    if not isinstance(value, dict) or value.get("who") not in ("no", "own", "same") \
            or value.get("updates", "list_only") not in ("allow", "list_only"):
        return error("Choose one.")
    others = value["who"] != "no"
    return ok(value={"who": value["who"], "view_first": bool(others and value.get("view_first", True)),
                     "notice": bool(others and value.get("notice", True)),
                     "updates": value.get("updates", "list_only") if others else "allow"})


def from_shared(value, answers: dict, facts: dict) -> dict:
    return ok() if isinstance(value, bool) else error("Choose one.")


def folders(value, answers: dict, facts: dict) -> dict:
    if not isinstance(value, list) or len(value) > 50:
        return error("Choose the folders.")
    home, root, found = facts["home"], Path(facts.get("_root", "/")), []
    for one in (str(each).strip() for each in value):
        if not one:
            continue
        path = os.path.normpath(re.sub(r"^~(?=/|$)", home, one))
        if ":" in path:
            return error("This folder has a colon in its name; choose the one above it.", path=one)
        if not path.startswith("/"):
            return error(f"{one} is no full path; it begins with / or ~.", path=one)
        try:
            there = os.stat(root / path.lstrip("/"))
        except OSError:
            return error(f"There is no folder {path}.", path=one)
        if not stat.S_ISDIR(there.st_mode) or there.st_uid != facts["uid"]:
            return error(f"{path} is no folder of yours.", path=one)
        found.append(path)
    if not found:
        return ok("Then your home folder is used.", value=[home])
    return ok(value=list(dict.fromkeys(found)))


def pin(value, answers: dict, facts: dict) -> dict:
    if value is None:
        return ok()
    if has_pin(facts):
        return error("This PC has a PIN. It stays.")
    try:
        pins.rules(value)
    except VpcError as refused:
        return error(refused.msg)
    if not value.isascii():
        return error("Only what an ordinary keyboard types: the pad on the phone has nothing else.")
    return note(SHARED_PIN) if shared_of(answers, facts) == "same" else ok()


def login(value, answers: dict, facts: dict) -> dict:
    how = value.get("how") if isinstance(value, dict) else None
    if how == "later":
        return ok()
    if how not in ("new", "join"):
        return error("Choose one.")
    if not (answers.get("pin") or has_pin(facts)):
        return error("Set the PIN first; the password needs it.")
    invite, others = invitation(answers), shared_of(answers, facts) != "no"
    if how == "join":
        return ok() if invite and invite.get("login") else error("This invitation brings no web login.")
    if others and invite and not invite["from"]["shared"]:
        return error(f"This PC belongs with {invite['from']['name']}, which only you use, so it cannot have a "
                     "password of its own.")
    names = [answers.get("name") or "", *(invite or {}).get("names", ())]
    reason = passwords.check(str(value.get("user") or ""), str(value.get("password") or ""), names)
    if reason:
        return error(reason)
    return note(SHARED_PASSWORD) if others else ok()
