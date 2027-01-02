"""The removal (install.md 5, contracts 28.6): the bot first, whatever needs the network is a note, and nothing of
others is touched. Every step of the user runs before /opt/vpc goes, because his part of this program lies there."""
from ..do import Do
from .bot import NAME as BOT
from .bot import STARTS, UNIT, in_place, old_bot
from .desktop import NAME as EXTENSION
from .units import service
from .want import emptied, want

KEPT = "/var/lib/vpc-setup/before"          # the unit of the old bot as the setup found it


def _gone(path: str, root: bool = True) -> Do:
    return Do(f"Removing {path}", root=root, call="gone", args={"path": path})


def _first(w, facts: dict, purge: bool) -> list[Do]:
    """Changes that wait are undone, the bot stops, the PC says goodbye; all of this needs the services."""
    todo = [Do("Noting the removal", root=True, call="state", args={"set": {"state": "removing"}})]
    if not w.staging:                           # after --staging the bot here is still the one of before
        todo.append(Do("Stopping the bot", root=True, call="service", args={"name": BOT, "do": "stop", "ours": True}))
    if w.app:
        # at its start the root service takes back what was changed and not kept
        todo.append(Do("Undoing changes that wait", root=True, call="service", soft=True,
                       args={"name": "vpc-root", "do": "restart", "settle": 5}))
        todo.append(Do("Ending the terminals as root", root=True, call="service",
                       args={"name": "vpc-root", "do": "end_terminals"}, soft=True))
    if not purge:
        todo.append(Do("Keeping the address and the keys for a next setup", root=True, call="kept", args={}))
    if w.app and not w.staging:
        todo.append(Do("Telling your other PCs", root=True, call="admin", soft=True, timeout=10,
                       args={"cmd": "leave", "args": {"purge": purge}}))
    if not w.staging:
        other = next((h for h, p in (facts.get("peers") or {}).items() if p.get("page") != "none"), None)
        todo.append(Do("Taking this PC off the list of the bot", call="board", args={"on": False}, soft=True,
                       timeout=10))
        todo.append(Do("Giving the menu of the bot back", call="dress", soft=True, timeout=10,
                       args={"off": True, "host": other} if other else {"off": True}))
    return todo


def _services(w, facts: dict) -> list[Do]:
    todo = []
    if w.app:
        todo += [service("Stopping your service", "vpc-agent", what, user=True) for what in ("stop", "disable")]
        todo += [Do("Removing the unit of your service", call="gone",
                    args={"path": f"{w.home}/.config/systemd/user/vpc-agent.service"}),
                 service("Reading your units again", "vpc-agent", "daemon-reload", user=True),
                 Do("Removing the root service", root=True, call="unit_off", args={"name": "vpc-root.service"})]
    # after `--staging` the bot here is still the one of before, unless a `--golive` that could not be put back left ours
    if not w.staging or (facts.get("bot") and not in_place(facts)):
        todo += [Do("Removing the bot of this program", root=True, call="unit_off", args={"name": f"{BOT}.service"}),
                 Do("Putting your old bot's unit back", root=True, call="put_back",
                    args={"path": UNIT, "from": "before"}),
                 service("Reading the units again", BOT, "daemon-reload")]
        # `disable` above took its start with the PC too. His unit that was in place all along keeps what he gave it.
        if facts.get("before_unit") is not False and not in_place(facts):
            todo += [Do(STARTS[what], root=True, call="service", args={"name": BOT, "do": what}, soft=True)
                     for what in old_bot(facts)[1]]
    if w.app and not (facts.get("installed") or {}).get("linger_was"):
        todo.append(Do("Setting linger back", root=True, call="linger", args={"on": False}, soft=True))
    if w.app and facts.get("desktop") == "gnome":
        todo.append(Do("Removing the GNOME extension", call="extension", soft=True,
                       args={"name": EXTENSION, "on": False}))
    return todo


def do(answers: dict, facts: dict, release) -> list[Do]:
    w = want(answers, facts, release)
    purge = bool(answers.get("purge"))
    todo = _first(w, facts, purge) + _services(w, facts)
    home = w.home
    # the venvs go with their folder. The cache is last: install.sh unpacked this program there, and every step of the
    # user before it runs a file of it
    users = [f"{home}/docketrun-assist-setup.html", w.botenv, f"{home}/.config/vpc", w.venv.rsplit("/", 1)[0]]
    todo += [_gone(path, False) for path in users]
    todo += emptied(home, (facts.get("installed") or {}).get("folders_missing") or [])
    if (mode := (facts.get("installed") or {}).get("settings_mode")) is not None:    # it was there before the setup
        todo.append(Do("Giving your settings folder its mode back", call="folder",
                       args={"path": f"{home}/.config/claude-rc-bot", "mode": mode, "owner": "user"}))
    todo.append(_gone(f"{home}/.cache/docketrun-assist", False))
    todo += [_gone(path) for path in ("/usr/local/bin/vpc", "/opt/vpc.new", "/opt/vpc.older", "/opt/vpc.before",
                                      "/opt/vpc")]
    todo += [Do("Removing the start-up check", root=True, call="unit_off", args={"name": "vpc-setup-boot.service"}),
             _gone("/usr/local/lib/vpc-setup-boot")]
    if isinstance(answers.get("packages"), list) and answers["packages"]:        # before purge takes packages.txt
        todo.append(Do("Removing the packages that came with it", root=True, call="apt_gone",
                       args={"names": answers["packages"]}, timeout=0))
    if purge:                                   # before /etc/vpc goes: it says whether a CAA entry names the account
        todo.append(Do("Deleting the address, the PIN, the devices and the log", root=True, call="purge", args={}))
    todo.append(_gone("/etc/vpc"))
    if facts.get("registered") and not answers.get("from_apt"):
        todo.append(Do("Removing the package docketrun-assist", root=True, call="apt_own", args={}, timeout=0))
    # the old unit is in place again, and the next setup keeps the one that is there then. Not earlier: the line after a
    # removal that was broken off and finished asks for this folder
    todo.append(_gone(KEPT))
    if not purge:       # last: until here a broken-off removal finds its own version only there (prepare._began)
        todo.append(Do("Removing the copies of the program", root=True, call="releases_gone", args={}))
    return todo
