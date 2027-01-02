"""The page 3.9 (contracts 30.4): which lines there are, and their state. `tests` starts each once, beside the others,
and answers with what is known so far; `one` tries one line now, for [Try again] and for the last steps of a run."""
import json
import threading
import time
from pathlib import Path

from . import telegram
from .checked import OLD_AGAIN
from .probes import LIST, Probes

SAYS = {"bot": "The bot answers.", "root": "The root service runs.", "agent": "The service of your user runs.",
        "front": "Your server lets this PC in.", "cert": "The address has a certificate.", "page": "The app opens.",
        "screen": "The screen can be shown.", "phone": "Connect your phone."}
PROBE = {"bot": "bot", "root": "root_service", "agent": "agent_service", "front": "front", "cert": "cert",
         "page": "page", "screen": "screen"}
ROWS: dict[str, dict] = {}
_about: dict = {}                       # what `tests` was told about this run, for the lines of one()
_lock = threading.Lock()
make = Probes                           # a test puts its own here


def _row(id: str, state: str, why: str = "", say: str = "") -> dict:
    return {"id": id, "say": say or SAYS.get(id, id), "state": state} | ({"why": why} if why else {})


def _not_ours(probes) -> bool:
    """The bot of this program is not the one that answers: a test setup, or `--bot-back` was his choice."""
    return bool(probes.setup.get("staging") or probes.setup.get("bot_back"))


def _ids(probes, facts: dict, answers: dict) -> list[str]:
    ids = [] if probes.setup.get("staging") and probes.old_bot() is None else ["bot"]
    if not _not_ours(probes):               # an old program keeps no list of the PCs
        ids.append("list")
    if probes.setup.get("form") != "app":
        return ids
    ids += ["root", "agent", "front", "cert", "page"]
    if (facts or {}).get("desktop") not in (None, "none"):
        ids.append("screen")
    ids.append("phone")
    if probes.admin("status").get("login") in (True, "set"):
        ids.append("login")
    if (answers or {}).get("invite"):
        ids.append("peer")
    return ids


def _login(probes) -> dict:
    host = probes.agent.get("host", "")
    return _row("login", "works", say=f"Sign in on the web: https://{host}") | {"copy": f"https://{host}"}


def _phone(probes) -> dict:
    devices = probes.admin("devices").get("rows") or []
    if not devices:
        bot = _about.get("bot") or probes.page_settings.get("bot") or "your_bot"
        return _row("phone", "waits", f"On your phone: open @{bot}, tap Assist, then Scan QR.")
    first = devices[0]
    name = first.get("label") or "A"
    if _about.get("invite"):
        return _row("phone", "works", say=f"{name}'s phone is connected (from the invitation).") | \
            {"remove": f"sudo vpc remove {first.get('id')}"}
    return _row("phone", "works", say=f"{name} is connected.")


def _peer(probes) -> dict:
    status = probes.admin("status")
    joining = status.get("joining")
    if joining is None:                                 # a vpc-root that does not tell it yet
        try:
            joining = json.loads((probes.root / "var/lib/vpc/joining.json").read_text("utf-8"))
        except (OSError, ValueError):
            joining = None
    name = _about.get("peer") or "your other PC"
    if not joining:
        if _about.get("peer_host") in _listed_hosts(probes):
            return _row("peer", "works", say=f"{name} knows this PC.")
        why = f"{name} does not know this PC. Make a new invitation there, then: sudo vpc setup --change join."
    else:
        until = joining.get("until")
        when = time.strftime("%d %B %H:%M", time.localtime(until)) if isinstance(until, int) else "the invitation ends"
        why = joining.get("error") or f"{name} does not answer. It follows by itself when {name} is on, until {when}."
        if joining.get("error") and joining.get("tries"):
            why += f" This PC tries until {when}."
    return _row("peer", "fails", why, f"{name} knows this PC.")


def _listed_hosts(probes) -> list:
    """The PCs that are joined with this one, from the list that vpc-root writes (27.1)."""
    try:
        found = json.loads((probes.root / "etc/vpc/pcs.json").read_text("utf-8"))
        return [one["host"] for one in found["peers"]]
    except (OSError, ValueError, KeyError, TypeError):
        return []


def _list(probes) -> dict | None:
    try:
        names, mine = probes.listed()
    except (OSError, telegram.Refused):
        return _row("list", "fails", LIST, "The other PCs of this bot.")
    if not names:
        return None
    say = f"The other PCs of this bot: {', '.join(names)}."
    return _row("list", "works" if mine else "fails", "" if mine else LIST, say)


def _try(probes, id: str) -> dict | None:
    """One line, tried now; None for a line that turned out not to apply."""
    try:
        if id == "bot" and _about.get("old"):   # ours did not live: the old one in its place is no answer of ours
            return _row(id, "fails", OLD_AGAIN)
        if id == "bot" and _not_ours(probes) and (found := probes.old_bot()):
            said = "Your old bot answers." if found[0] == "works" else "Your old bot does not run."
            return _row(id, *found, say=said)
        special = {"list": _list, "phone": _phone, "login": _login, "peer": _peer}.get(id)
        if special:
            return special(probes)
        if id not in PROBE:
            return _row(id, "fails", "There is no such line.")
        state, why = getattr(probes, PROBE[id])()
    except Exception as error:                  # noqa: BLE001 - a probe that breaks is a line that fails, not a page
        return _row(id, "fails", f"It could not be looked at ({type(error).__name__}).")
    return _row(id, state, why)


def _fill(probes, id: str) -> None:
    found = _try(probes, id)
    with _lock:
        if found is None:
            ROWS.pop(id, None)
        else:
            ROWS[id] = found


def tests(facts: dict, answers: dict) -> list[dict]:
    if (facts or {}).get("old_bot_back"):       # as run.py found it; a later call may bring no facts
        _about["old"] = True
    with _lock:
        started = bool(ROWS)
    if not started:
        invite = None
        if (answers or {}).get("invite"):
            from . import line
            try:
                invite = line.read(answers["invite"], now=0)    # one that ended is still of the same PC
            except ValueError:
                invite = None
        sender = (invite or {}).get("from", {})
        _about.update(bot=(answers or {}).get("bot_username"), invite=bool(invite), peer=sender.get("name"),
                      peer_host=sender.get("host"))
        probes = make()
        ids = _ids(probes, facts, answers)
        with _lock:
            ROWS.update({id: _row(id, "running") for id in ids})
        for id in ids:
            threading.Thread(target=_fill, args=(probes, id), daemon=True).start()
    with _lock:
        return [dict(row) for row in ROWS.values()]


def one(id: str, build: str = "") -> dict:  # noqa: A002 - the name of contracts 30.4
    """build: the version the page has to be of, when a run asks before it has noted it in setup.json."""
    probes = make()
    if build:
        probes.setup = probes.setup | {"build": build}
    found = _try(probes, id) or _row(id, "works")
    with _lock:
        if id in ROWS:
            ROWS[id] = found
    return dict(found)
