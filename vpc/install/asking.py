"""How each question is asked in a terminal: the value that `/api/check` takes, in the words of the page."""
from . import installed
from .questions import WITHOUT
from .shown import HIDDEN
from .terminal import Back

KEPT = "(set; Enter keeps it)"


def _labels(choices: list[dict]) -> tuple[list[str], list[str]]:
    return [one["label"] for one in choices], [one.get("hint", "") for one in choices]


def _typed(term, q: dict, prompt: str, hidden: bool = False):
    """What is typed, else what stands there already."""
    current = q.get("value")
    if current == HIDDEN:
        prompt = f"{prompt} {KEPT}"
    elif isinstance(current, str) and current:
        prompt = f"{prompt} [{current}]"
    found = (term.hidden if hidden else term.line)(f"{prompt}:", q["hint"])
    return found or current or ""


def invite(term, setup, q: dict):
    """It holds the token, so it is read like a password."""
    return _typed(term, q, "Invitation, or Enter for your first PC", hidden=True)


def name(term, setup, q: dict):
    return _typed(term, q, "Name")


def shared(term, setup, q: dict):
    choices = [one for one in q["choices"] if "value" in one]
    current = (q.get("value") or {}).get("who", "no")
    at = next((i for i, one in enumerate(choices) if one["value"] == current), 0)
    who = choices[term.pick(*_labels(choices), default=at, hint=q["hint"])]["value"]
    if who != "no" and current == "no" and setup.facts.get("installed"):     # what sharing ends wants a yes
        rows = installed.menu(setup.facts, setup.release, setup.root)
        lost = next((row["text"] for row in rows if row["what"] == "change:shared"), "")
        if lost and not term.yes(f"{lost} Go on?"):
            raise Back()
    out = {"who": who}
    if who != "no":
        for one in (each for each in q["choices"] if "switch" in each):
            on = term.yes(f"{one['label']}? {one['hint']}", default=True)
            out[one["switch"]] = ("list_only" if on else "allow") if one["switch"] == "updates" else on
    return out


def from_shared(term, setup, q: dict):
    choices = q["choices"]
    at = 1 if q.get("value") is False else 0
    return choices[term.pick(*_labels(choices), default=at, hint=q["hint"])]["value"]


def server(term, setup, q: dict):
    choices = q["choices"]
    for number, one in enumerate(choices, 1):
        term.say(f"  {number}) {one['label']}")
    while True:
        current = q.get("value")
        found = term.hidden("Line of your server, an address, or a number" + (f" {KEPT}" if current == HIDDEN else "")
                            + ":", q["hint"])
        if found.isdigit() and 0 < int(found) <= len(choices):
            return choices[int(found) - 1]["value"]
        if found or current:
            return found or current
        if not any(one["value"] == {"no_address": True} for one in choices):
            return ""
        term.say("", *WITHOUT)
        if term.yes("Go on without an address?"):
            return {"no_address": True}


def bot(term, setup, q: dict):
    choices, value = q["choices"], {"token": ""}
    if choices:
        value = choices[term.pick(*_labels(choices), hint=q["hint"])]["value"]
    if "token" not in value:
        return value
    token = term.hidden("Token of the bot" + (f" {KEPT}" if q.get("value") == HIDDEN else "") + ":", q["hint"])
    return HIDDEN if not token and q.get("value") == HIDDEN else {"token": token}


def _number(term, setup):
    """Typed by hand, and proven by a number that the bot sends there."""
    while True:
        found = term.line("Your Telegram number:", "Send /start to @userinfobot to see it.")
        if found.isdigit():
            break
    sent = setup.check("owner", {"id": int(found), "number": None})
    term.say(sent["text"])
    if not sent["found"].get("sent"):
        return None
    return {"id": int(found), "number": term.line("Number:")}


def owner(term, setup, q: dict):
    if q["kind"] == "choice":                      # the bot that runs here: he says which of its owners he is
        picked = q["choices"][term.pick(*_labels(q["choices"]), default=None)]["value"]
        return _number(term, setup) if picked == "other" else picked
    again = False
    while True:
        found = setup.start(again)
        if found.get("type_number"):
            return _number(term, setup)
        term.qr(found["qr"])
        term.say(found["link"], "Waiting for Start …")
        until = term.clock() + 60
        while found["state"] != "found" and term.clock() < until:
            term.sleep(2)
            found = setup.start()
        if found["state"] != "found":
            typed = term.line("Nothing came? Type your Telegram number, or Enter to wait again:",
                              "Send /start to @userinfobot to see it.")
            if typed.isdigit():
                term.say(setup.check("owner", {"id": int(typed), "number": None})["text"])
                return {"id": int(typed), "number": term.line("Number:")}
            continue
        term.say(f"Start came from {found['owner']['name']}.")   # the check says who is the owner
        if not term.yes("Is that somebody else?"):
            return found["owner"]["id"]
        again = True


def folders(term, setup, q: dict):
    offered = [one["value"] for one in q["choices"]]
    for number, one in enumerate(offered, 1):
        term.say(f"  {number}) {one}")
    found = term.line("Numbers to keep, or folders separated by commas (Enter: all of them):", q["hint"])
    if not found:
        return q.get("value") or offered
    numbers = found.replace(",", " ").split()
    if all(part.isdigit() for part in numbers):
        return [offered[int(part) - 1] for part in numbers if 0 < int(part) <= len(offered)]
    return [part.strip() for part in found.split(",")]


def _twice(term, what: str, hint: str = "") -> str:
    while True:
        first = term.hidden(f"{what}:", hint)
        if not first or term.hidden(f"{what} again:", hint) == first:
            return first
        term.say("The two are not the same.")


def pin(term, setup, q: dict):
    if q["kind"] == "choice":
        return None
    if q.get("value") == HIDDEN and term.yes("A PIN is typed already. Keep it?", default=True):
        return HIDDEN
    return _twice(term, "PIN, or Enter to set it later on the phone", q["hint"]) or None


def login(term, setup, q: dict):
    choices = q["choices"]
    how = choices[term.pick(*_labels(choices), default=len(choices) - 1, hint=q["hint"])]["value"]
    if how != "new":
        return {"how": how}
    return {"how": "new", "user": term.line("Name for the web:"), "password": _twice(term, "Password")}


ASK = {one.__name__: one for one in (invite, name, shared, from_shared, server, bot, owner, folders, pin, login)}
