"""The list of every kind of run (contracts 28.2, 30.4). Pure: it decides from the answers, the facts and the
release, and run.py acts."""
from dataclasses import replace

from .do import Do
from .installed import which_bot
from .questions import asked
from .releasefile import Damaged, Release, release  # noqa: F401 - the names of contracts 30.4
from .steps import bot, desktop, files, join, packages, remove, settings, system, units, verify
from .steps.want import CHANGES

KINDS = ("new", "update", *CHANGES, "repair", "golive", "remove", "back", "bot-back")


def _restart(say: str) -> Do:
    """Ours only: the bot of before is left alone."""
    step = units.service(say, "claude-rc-bot", "restart")
    return replace(step, args=step.args | {"ours": True}, soft=True)


def _bot(given: tuple) -> list[Do]:
    """The steps of the bot. Its own menu and button are written last: after it was dressed, it starts once more."""
    todo = bot.do(*given)
    calls = {do.call for do in todo}
    if {"dress", "check"} <= calls:         # no check: ours is switched off, and stays off (28.6)
        todo += [_restart("Starting the bot again, so that its own menu is the last"),
                 Do("Waiting for the bot once more", call="check", args={"id": "bot", "seconds": 60}, timeout=90,
                    soft=True)]
    return todo


def _golive(given: tuple) -> list[Do]:
    """Certificates and service only while the PC is on the test directory (`staging`): the real certificate and the
    account that a CAA entry names are never removed. A live PC gets our bot back, or is told that it has it."""
    facts = given[1]
    installed = facts.get("installed") or {}
    if installed.get("staging"):
        # the last checks ask for it, so the run would be put back; no step here starts it
        if not ((facts.get("services_now") or {}).get("vpc-root") or {"active": True})["active"]:
            raise bot.refusal("The root service does not run, so nothing was changed. To start it: "
                              "sudo systemctl enable --now vpc-root")
        return join.golive(*given) + _bot(given) + verify.do(*given)
    if facts.get("bot") and not bot.in_place(facts):
        public = "is public already" if installed.get("form") == "app" else "has no address to make public"
        raise bot.refusal(f"{installed.get('name') or 'This PC'} {public} and has the bot of this program. "
                          "Nothing was changed.")
    return _bot(given)


def plan(kind: str, answers: dict, facts: dict, release: Release) -> list[Do]:  # noqa: F811 - both named in 30.4
    if kind not in KINDS:
        raise ValueError(f"There is no run of the kind {kind}.")
    facts = {**facts, "kind": kind}
    given = (answers, facts, release)
    if kind == "remove":
        return remove.do(*given)
    if kind == "bot-back":
        return bot.back_to_old(*given)
    todo = system.do(*given)
    if kind == "golive":
        return todo + _golive(given) + system.finish(*given)
    todo += verify.before(*given) + units.before(*given)
    if kind in ("new", "update", "repair", "back", "change:address"):
        todo += packages.do(*given) + files.do(*given)
    todo += settings.do(*given)
    reload = Do("Telling the root service", root=True, call="admin", soft=True, args={"cmd": "reload", "args": {}})
    if kind == "change:server":
        todo.append(reload)
    if kind != "change:join":
        services = units.do(*given)
        todo += services + desktop.do(*given) + _bot(given)
        if services and kind in ("change:name", "change:shared"):     # 27.1: the page rule anew, at once
            todo.append(reload)
    todo += verify.do(*given) + join.do(*given)
    if kind in ("change:join", "change:server") and system.joins_again(kind, facts) and units.ours_was(facts)["active"]:
        todo.append(_restart("Starting the bot again, so that it reads the new date"))     # no other step starts it
    if kind == "change:address" and (facts.get("installed") or {}).get("form") == "app":
        # it cannot be put back, so it waits until nothing can put the new address back any more
        todo.append(Do("Forgetting the browsers of the old address", root=True, call="admin", soft=True,
                       args={"cmd": "remove_browsers", "args": {}}))
    if kind in ("new", "update", "repair", "back") and services:      # the bot alone has no root service
        todo.append(Do("Telling the root service that the setup is over", root=True, call="admin", soft=True,
                       args={"cmd": "setup", "args": {"on": False}}))
    return todo + system.finish(*given)


def _row(title: str, rows: list, change: str = "") -> dict:
    return {"title": title, "rows": rows, "change": change}


def groups(answers: dict, facts: dict, todo: list[Do]) -> list[dict]:
    """The summary before [Install] (adding-a-pc.md 3.8). Never a value of a secret, only that it is set. A run of
    `facts["kind"]` that asks nothing says which bot answers. PIN and login stand only in a run that asks for them
    (without a kind: a first setup); every other one leaves them as they are."""
    kind = facts.get("kind")
    asks_nothing = kind in ("golive", "bot-back", "update")
    told = {**(facts.get("answers") or {}), **answers}
    installed = facts.get("installed") or {}
    shared = (told.get("shared") or {}).get("who", "no") != "no"
    server = told.get("server")
    out = [_row("This PC", [told.get("name") or installed.get("name") or "",
                            "Other people use it" if shared else "Only you use it"], "name")]
    if isinstance(server, dict) and server.get("no_address"):
        out.append(_row("Address", ["None: only the bot works."], "server"))
    else:
        host = (answers.get("front") or {}).get("host") or installed.get("host") or "<host>"
        out.append(_row("Address", [f"https://{host}"], "server"))
    given = told.get("bot") or {}
    how = "A new token" if "token" in given else "The same bot as your other PCs" if given.get("same") else \
        "The bot of this PC, as it is"
    out.append(_row("Bot", [which_bot(kind, facts)]) if asks_nothing else _row("Bot", [how], "bot"))
    out.append(_row("Folders", list(told.get("folders") or [facts.get("home", "")]), "folders"))
    if any(one.id == "pin" for one in asked(kind or "new", facts, told)):
        login = (told.get("login") or {}).get("how", "later")
        out.append(_row("PIN and login", [
            "PIN: set" if told.get("pin") else "PIN: later, on the phone or with sudo vpc pin",
            {"new": "Web login: set", "join": "Web login: the one of your other PC"}.get(login, "Web login: later")],
            "pin"))
    names = next((list(do.args["names"]) for do in todo if do.call == "apt"), [])
    if names:
        out.append(_row("Packages", [f"Up to {len(names)} packages from Ubuntu and what they need, nothing is "
                                     "upgraded.", *names]))
    on = {do.args["name"] for do in todo if do.call in ("service", "user_service") and do.args["do"] == "enable"}
    units_ = sorted(on & {do.args["name"].removesuffix(".service") for do in todo if do.call in ("unit", "user_unit")})
    if units_:       # a service that he switched off stays off, so it is not one that starts with the PC (28.6)
        count = "1 service that starts" if len(units_) == 1 else f"{len(units_)} services that start"
        out.append(_row("Services", [f"{count} with the PC", *units_]))
    return out
