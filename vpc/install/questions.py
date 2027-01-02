"""The questions of the setup as data (contracts 28.3, adding-a-pc.md 3), which of them apply now, what stands in their
fields, and whether a value is right. Page and terminal show these words."""
import re
from dataclasses import dataclass

from . import line
from .answer import error

ORDER = ("invite", "name", "shared", "from_shared", "server", "bot", "owner", "folders", "pin", "login")
BY_KIND = {"new": ORDER, "change:name": ("name",), "change:server": ("server",), "change:shared": ("shared",),
           "change:address": ("invite", "from_shared", "server", "pin", "login"),
           "change:join": ("invite", "from_shared"), "change:bot": ("bot", "owner")}
RESERVED = ("setup", "all", "both")
WITHOUT = ("Without an address only the bot works.",
           "Works: projects and Claude sessions, start and stop, output, Claude and GitHub login, Face Guard, RAM, "
           "disk and load of the PC, files up to 20 MB from the chat into the folder \"From Telegram\".",
           "Does not work: the app in Telegram, in the browser and on the home screen; screen, terminal, files, code, "
           "settings, network and devices, speed test and network rates, processes, services, logs, updates and "
           "restart; notifications; the web login; files from this PC into the chat.",
           "You can add an address later. Nothing has to be set up again.")
STAYS = "To go on with the bot alone: remove the app and set up again."
SHARED_PIN = ("Others use this PC with your login and could read this PIN. Take one that you use on no other PC.")
SHARED_PASSWORD = ("Other people use this PC with your login and could read this password. "
                   "Take one that you use nowhere else.")
SHARED_BOT = ("Whoever uses this PC with your login can read the token, and with it your chat and every file in it. "
              "A bot of its own for this PC is safer: BotFather, /newbot, takes a minute.")


@dataclass(frozen=True)
class Question:
    id: str
    text: str
    hint: str
    kind: str                       # line | secret | choice | folders | wait | login
    choices: tuple = ()


def invitation(answers: dict) -> dict | None:
    try:
        found = line.read(answers.get("invite") or "")
    except ValueError:
        return None
    return found if found["kind"] == "invite" else None


def shared_of(answers: dict, facts: dict) -> str:
    told = answers.get("shared") or (facts.get("answers") or {}).get("shared") or {}
    return told.get("who", "no")


def has_pin(facts: dict) -> bool:
    return bool((facts.get("kept") or {}).get("pin"))


def _choice(value, label: str, hint: str = "") -> dict:
    return {"value": value, "label": label, "hint": hint}


def _invite(facts, answers, invite) -> Question:
    return Question("invite", "Invitation from another of your PCs",
                    "Another of your PCs already runs Docketrun Assist? Open it in the app: Your PCs, Add a PC, Make an "
                    "invitation. Paste it here, and most questions are answered.", "line")


def _name_q(facts, answers, invite) -> Question:
    return Question("name", "Name of this PC", "Short, as you say it: office, laptop, girni.", "line")


def _shared_q(facts, answers, invite) -> Question:
    switches = tuple({"switch": key, "label": label, "hint": hint} for key, label, hint in (
        ("view_first", "Look first", "The screen opens for looking; control needs a second tap."),
        ("notice", "Show a notice", "Whoever sits here sees it while you look."),
        ("updates", "Leave packages alone", "The app lists updates and changes none.")))
    return Question("shared", "Do other people use this PC?",
                    "A restart or shutdown always names who is signed in.", "choice", (
                        _choice("no", "No, only me."),
                        _choice("own", "Yes, with their own login.",
                                "They cannot see your files, but they share the machine."),
                        _choice("same", f"Yes, with my login ({facts.get('user', '')}).",
                                "Everything that you can do here, they can do too, also with this program."),
                        *switches))


def _from_q(facts, answers, invite) -> Question:
    name = invite["from"]["name"]
    return Question("from_shared", f"Do other people use {name}?", "", "choice", (
        _choice(True, "Yes", f"Then {name}'s page may not open this PC, and your phone is connected with a code at "
                             "the end."),
        _choice(False, "No, only me", f"Then {name}'s page opens this PC too, and the phone that made the invitation "
                                      "is connected at once.")))


def _server_q(facts, answers, invite) -> Question:
    choices = []
    kept = (facts.get("kept") or {}).get("host")
    if kept and not facts.get("installed"):
        choices.append(_choice({"kept": True}, f"The address this PC had: https://{kept}"))
    if (facts.get("installed") or {}).get("form") != "app":
        choices.append(_choice({"no_address": True}, "Go on without an address") | {"box": list(WITHOUT)})
    return Question("server", "Public address, or the line of your server",
                    "To open this PC from your phone or any browser it needs an address on the internet. It goes "
                    "through your server.", "line", tuple(choices))


def _bot_q(facts, answers, invite) -> Question:
    """Which bot comes first is the one that is taken without a word: the one that runs here, on a shared PC else a
    bot of its own (28.4)."""
    name = f": @{facts['_bot_name']}." if facts.get("_bot_name") else "."
    keep = _choice({"keep": True}, f"The bot that runs on this PC{name}")
    choices = []
    if facts.get("bot") and facts.get("bot_says"):
        choices = [keep, _choice({"token": ""}, "Another bot")]
    if invite and invite.get("bot"):
        at = f" (@{facts['_invite_bot']})" if facts.get("_invite_bot") else ""
        same = _choice({"same": True}, f"The same bot as {invite['from']['name']}{at}")
        if choices:
            choices.append(same)
        else:
            own = _choice({"token": ""}, "A bot of its own")
            choices = [own, same] if shared_of(answers, facts) != "no" else [same, own]
    return Question("bot", "Token of the bot",
                    "In Telegram open @BotFather. A new bot: /newbot. One that you have: /mybots, your bot, "
                    "API Token.", "secret", tuple(choices))


def _owner_q(facts, answers, invite) -> Question:
    owners = facts.get("_owners") or []
    if not owners:
        return Question("owner", "Tap Start in your bot", "Open this link on your phone and tap Start.", "wait")
    called = [f"{one['name'] or 'Somebody'} (…{str(one['id'])[-4:]})" for one in owners]
    text = f"Your bot answers {called[0]}. Is that you?" if len(owners) == 1 else "Which one is you?"
    choices = [_choice(one["id"], "Yes" if len(owners) == 1 else label) for one, label in zip(owners, called)]
    hint = "" if len(owners) == 1 else "The others stay allowed in the chat; they cannot open the app."
    return Question("owner", text, hint, "choice", (*choices, _choice("other", "No, somebody else")))


def _folders_q(facts, answers, invite) -> Question:
    found = tuple(_choice(one, one) for one in proposed(facts)["folders"])
    hint = "Claude can be started in every folder below these."
    return Question("folders", "Where are your projects?",
                    hint if found else f"{hint} Then your home folder is used.", "folders", found)


def _pin_q(facts, answers, invite) -> Question:
    if has_pin(facts):
        return Question("pin", "PIN for this PC", "This PC has a PIN. It stays.", "choice",
                        (_choice(None, "Keep it"),))
    hint = ("You type it on the phone before anything can be controlled. Forget it, and you set a new one here with: "
            "sudo vpc pin.")
    if shared_of(answers, facts) == "same":
        hint = f"{hint} {SHARED_PIN}"
    return Question("pin", "PIN for this PC", hint, "secret", (
        _choice(None, "Set it later on the phone", "Until then the phone can look, and nothing can be changed."),))


def _login_q(facts, answers, invite) -> Question:
    later = _choice("later", "Later", "The app in Telegram and the code from this PC work without it.")
    title = "Name and password for the web"
    if not (answers.get("pin") or has_pin(facts)):
        return Question("login", title, "Set the PIN first; the password needs it.", "login", (later,))
    choices = [_choice("new", "Set it now", SHARED_PASSWORD if shared_of(answers, facts) != "no" else "")]
    if invite and invite.get("login"):
        sender = invite["from"]["name"]
        choices.append(_choice("join", f"Use the login of {sender}",
                               f"Sign in at {sender}'s address, this PC appears there."))
    return Question("login", title,
                    "Then you open this PC's address in any browser and sign in. The first time you control something "
                    "from a new browser, you confirm it on your phone. Change it later here with: sudo vpc login.",
                    "login", (*choices, later))


MAKE = {"invite": _invite, "name": _name_q, "shared": _shared_q, "from_shared": _from_q, "server": _server_q,
        "bot": _bot_q, "owner": _owner_q, "folders": _folders_q, "pin": _pin_q, "login": _login_q}


def asked(kind: str, facts: dict, answers: dict) -> list[Question]:
    """What applies now, in order."""
    invite = invitation(answers)
    server = answers.get("server")
    bot_alone = isinstance(server, dict) and bool(server.get("no_address"))
    had_app = (facts.get("installed") or {}).get("form") == "app"
    out = []
    for one in BY_KIND.get(kind, ()):
        if one == "from_shared" and not (invite and shared_of(answers, facts) == "no"):
            continue
        if one in ("pin", "login") and (bot_alone or (kind == "change:address" and had_app)):
            continue
        out.append(MAKE[one](facts, answers, invite))
    return out


def _slug(name: str) -> str:
    cut = re.sub(r"^[^a-z]+", "", re.sub(r"[^a-z0-9-]+", "-", name.lower()))[:20].rstrip("-")
    return cut if cut and cut not in RESERVED else "pc"


def proposed(facts: dict) -> dict:
    """The values that stand in the fields."""
    before, says = facts.get("answers") or {}, facts.get("bot_says") or {}
    kept = facts.get("kept") or {}
    others = bool((facts.get("others") or {}).get("users"))
    shared = {"who": "own" if others else "no", "view_first": others, "notice": others,
              "updates": "list_only" if others else "allow"}
    out = {"name": before.get("name") or says.get("name") or kept.get("name") or _slug(facts.get("hostname") or ""),
           "shared": before.get("shared") or shared,
           "folders": before.get("folders") or says.get("folders") or facts.get("folders") or [],
           "login": {"how": "later"}}
    if kept.get("host") and not facts.get("installed"):
        out["server"] = {"kept": True}
    if facts.get("bot") and says:
        out["bot"] = {"keep": True}
    return out


def check(id: str, value, answers: dict, facts: dict) -> dict:  # noqa: A002 - the name of contracts 30.4
    """`facts` may carry what only the running program knows, under keys that begin with `_` (setup.py)."""
    from . import checks, values
    how = {one: getattr(checks if one in ("invite", "server", "bot", "owner") else values, one) for one in ORDER}
    return how[id](value, answers, facts) if id in how else error("There is no such question.")
