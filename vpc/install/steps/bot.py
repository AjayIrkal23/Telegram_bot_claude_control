"""The bot (install.md 1, step 9; contracts 28.6). The one that runs here keeps running until this step; its folder is
never touched, and when the new one does not live within 60 s its unit comes back as the run found it. The way back of a
run gives that old bot what it had when the run began; `--bot-back` and a removal that brings its unit back follow one
rule (`old_bot`)."""
from dataclasses import replace

from ..do import Do
from .switched import bot_left, in_place
from .system import SETUP
from .units import fill, ours_was, service
from .want import put, want

UNIT = "/etc/systemd/system/claude-rc-bot.service"
NAME = "claude-rc-bot"
STARTS = {"enable": "Starting your old bot with the PC", "start": "Starting your old bot"}
OTHERS = "Another PC uses this bot, and your old program would take its messages. Remove Docketrun Assist there first."
WAS_OFF = "Your old bot was switched off before the setup, so there is nothing to go back to."


def first_was(facts: dict) -> dict:
    """The bot of before as the first setup found it (`old_bot_was`). A setup.json without the field comes from a build
    that noted none: a bot that was found counts as enabled and active."""
    installed = facts.get("installed") or {}
    return installed.get("old_bot_was") or facts.get("old_bot_was") or {"enabled": True, "active": True}


def was(facts: dict) -> dict:
    """What a way back owes it now: what the first setup found, and running since a `--bot-back` started it."""
    found = first_was(facts)
    return found | {"active": True} if (facts.get("installed") or {}).get("bot_back") else found


def old_bot(facts: dict) -> tuple[str, tuple]:
    """(why it stays off, or ""; what it gets back of "enable" and "start"). It gets back only what it had, and nothing
    while another PC uses the same bot: its older program would take their messages."""
    own = (facts.get("answers") or {}).get("bot_id")
    if facts.get("others_on_bot") or any(own and peer.get("bot_id") == own and not peer.get("away")
                                         for peer in (facts.get("peers") or {}).values()):
        return OTHERS, ()
    had = was(facts)
    back = tuple(what for what, key in (("enable", "enabled"), ("start", "active")) if had[key])
    return "" if back else WAS_OFF, back


def _unit_back(say: str, **source) -> tuple:
    return (Do(say, root=True, call="put_back", args={"path": UNIT, **source}),
            service("Reading the units again", NAME, "daemon-reload"))


def old_back(had: dict) -> tuple:
    """His unit as this run found it, not the kept one of the first setup, which may lack what he has changed since; it
    runs, and starts with the PC, only if it did."""
    if had["active"]:
        todo = (*_unit_back("Your old bot runs again"), service(STARTS["start"], NAME, "restart"))
    else:           # ours is stopped first: putting the unit back does not end a process
        todo = (service("Stopping the new bot", NAME, "stop"), *_unit_back("Putting your old bot's unit back"))
    if not had["enabled"]:      # `enable` for our bot made the name start with the PC
        todo += (service("Ending its start with the PC", NAME, "disable"),)
    return todo


def do(answers: dict, facts: dict, release) -> list[Do]:
    w = want(answers, facts, release)
    if bot_left(w.kind, w.staging, facts):
        return []
    old = in_place(facts)
    had = facts.get("old_bot_now") or was(facts)    # the way back of this run: as it is now, not as before the first
    new = w.kind in ("new", "golive")
    # ours that he had switched off by hand stays off (28.6); a first setup, and ours in place of his, start it
    mine = {"enabled": True, "active": True} if new or old else ours_was(facts)
    todo = []
    if old:     # `start` would do nothing while ours still runs under this name
        todo.append(service("Stopping the bot that runs here", NAME, "stop", "restart" if had["active"] else "stop"))
    unlink = not had["enabled"] if old else new         # the way back ends the start with the PC that this run made
    todo.append(Do("Setting up the bot", root=True, call="unit",
                   args={"name": f"{NAME}.service", "text": fill(release, f"{NAME}.service", w, facts)},
                   back=put(UNIT)))
    if mine["enabled"]:
        todo.append(service("Starting the bot with the PC", NAME, "enable", ("disable", "stop") if unlink else ""))
    if answers.get("setup_nonce"):          # before it starts: the `/start setup-…` that waits is this PC's (28.3)
        todo.append(Do("Telling the new bot which /start is its own", call="note",
                       args={"key": "setup_nonce", "value": answers["setup_nonce"]}))
    if mine["active"]:
        todo.append(service("Starting the bot", NAME, "restart", "stop" if new or old else ""))
        todo.append(Do("Waiting for the bot to answer", call="check", timeout=90,
                       args={"id": "bot", "seconds": 60, "fatal": not (new and old)},
                       otherwise=old_back(had) if old else ()))
    else:       # a boot during a broken run may have started it from the files of before
        todo.append(replace(service("Restarting the bot if it runs", NAME, "try-restart"), soft=True))
    if not any(peer.get("host") for peer in (facts.get("peers") or {}).values()):
        # else the menu of the listening PC stays as it is (28.4)
        todo.append(Do("Setting the menu of the bot", call="dress",
                       args={} if not w.app else {"host": w.host}, soft=True))
    return todo


def refusal(why: str) -> Exception:
    """A kind of run that this PC cannot have now, said before anything is done."""
    from ..answering import Refused             # late: answering.py pulls in the whole setup

    class NotNow(Refused, ValueError):
        """The page and the terminal say a `Refused`, the root part a `ValueError`."""

    return NotNow(why)


def back_to_old(answers: dict, facts: dict, release) -> list[Do]:
    """`--bot-back`: the bot of before in place of ours; the app stays. When it does not stay up, ours runs again."""
    if facts.get("before_unit") is False:
        raise refusal("There is no bot of before on this PC.")
    why, back = old_bot(facts)
    if why:
        raise refusal(why)
    unit, reload = _unit_back("Your old bot runs again", **{"from": "before"})
    # the way back leaves the unit that is here as he had it, his own where it is in place already; `restart`, because
    # the old one may run by then
    ours = facts.get("old_bot_now") or ours_was(facts)
    todo = [service("Stopping the bot of this program", NAME, "stop", "restart" if ours["active"] else "stop"),
            service("Stopping the bot of this program", NAME, "disable", "enable" if ours["enabled"] else "disable"),
            replace(unit, back=put(UNIT)), reload]
    if "enable" in back:
        todo.append(service(STARTS["enable"], NAME, "enable"))
    return todo + [service(STARTS["start"], NAME, "restart", "stop"),        # he asks for it, so it is started
                   Do("Looking whether your old bot stays up", call="check", timeout=90,
                      args={"id": "oldbot", "seconds": 10, "fatal": True}),
                   Do("Noting the change", root=True, call="state", args={"set": {"bot_back": True}}, back=put(SETUP))]
