"""The beginning and the end of a run: the copy of the release, the bot's unit of before, the folders, setup.json."""
import time

from .. import offlist
from ..do import Do
from .switched import lines
from .want import put, want

SETUP = "/etc/vpc/setup.json"
BOT_UNIT = "/etc/systemd/system/claude-rc-bot.service"
STATES = {"new": "installing", "update": "updating", "repair": "updating", "back": "updating"}


def joins_again(kind: str, facts: dict) -> bool:
    """Whether the run writes a new `at`: joining again does (26.5), and so does a run of his on a PC that was taken off
    the list. The update of the package never does."""
    return kind == "change:join" or (kind != "update" and offlist.taken_off(facts))


def do(answers: dict, facts: dict, release) -> list[Do]:
    w = want(answers, facts, release)
    todo = []
    if w.kind != "back":                        # the version before is on the disk already, root-owned
        todo.append(Do("Copying this version and checking it", root=True, call="stage",
                       args={"from": facts.get("release_root", str(release.root))},
                       back=(Do("Removing the copy", root=True, call="gone", args={"path": w.rel}),), timeout=600))
    if w.kind in ("new", "change:address") and facts.get("bot"):
        kept = "/var/lib/vpc-setup/before"      # as him facts() sees only the folder, so an empty one must not stay
        gone = Do("Removing the empty folder for it", root=True, call="gone", args={"path": kept, "empty": True})
        todo.append(Do("Keeping the unit of the bot that runs here", root=True, call="keep",
                       args={"path": BOT_UNIT}, back=(*put(f"{kept}/claude-rc-bot.service"), gone)))
    folders = [("/etc/vpc", 0o755), ("/var/lib/vpc", 0o700)]    # the latter holds packages.txt, also with the bot alone
    if w.app:
        folders += [("/var/log/vpc", 0o750)]
    for path, mode in folders:
        todo.append(Do(f"Making {path}", root=True, call="folder",
                       args={"path": path, "mode": mode, "owner": "root"}, back=put(path)))
    data = {"state": STATES.get(w.kind, "changing"), "staging": w.staging, "user": w.user, "uid": w.uid}
    if w.kind == "new":
        data |= {"form": "app" if w.app else "bot", "build": w.build, "at": int(time.time()),
                 "by": "deb" if facts.get("registered") else "script", "name": w.name,
                 "linger_was": bool(facts.get("linger")), "folders_missing": facts.get("folders_missing") or [],
                 "settings_mode": facts.get("settings_mode"), "shared": answers.get("shared") or {"who": "no"}}
    if joins_again(w.kind, facts):          # later than the mark, also when the clock here is behind Telegram's
        data["at"] = max(int(time.time()), int(facts.get("off_at") or 0) + 1)
    if facts.get("old_bot_was") and not (facts.get("installed") or {}).get("old_bot_was"):
        data["old_bot_was"] = facts["old_bot_was"]
    todo.append(Do("Noting that the setup runs", root=True, call="state", args={"set": data}, back=put(SETUP)))
    return todo


def finish(answers: dict, facts: dict, release) -> list[Do]:
    w = want(answers, facts, release)
    installed = facts.get("installed") or {}
    build = w.build if w.copies else installed.get("build") or w.build
    say = f"{w.name} has version {build} now." if w.updating else f"{w.name} is set up."
    # a line of its own for each: a command ends some of them, and he copies it from the chat
    say = "\n".join([say, *(one["text"] for one in lines(w.kind, w.staging, facts))])
    data = {"state": "done", "staging": w.staging, "form": "app" if w.app else "bot",
            "name": w.name, "last": {"kind": w.kind, "build": build, "ok": True, "say": say, "at": int(time.time())}}
    if w.copies:
        data["build"] = build
    if installed.get("bot_back") and w.kind in ("golive", "change:bot"):    # the bot of this program runs again
        data["bot_back"] = False
    if w.kind in ("new", "change:shared"):
        data["shared"] = answers.get("shared") or {"who": "no"}
    todo = []
    if w.updating:          # this run has ended well, so only one version before it is kept
        todo += [Do("Removing the version before the last", root=True, call="gone", args={"path": "/opt/vpc.older"},
                    soft=True),
                 Do("Removing its environment", call="gone", args={"path": f"{w.venv}.older"}, soft=True)]
    todo.append(Do("Noting the result", root=True, call="state", args={"set": data}, back=put(SETUP)))
    if not w.staging:
        text = f"{w.name} is set up. Tap /start." if w.kind == "new" else say
        todo.append(Do("Telling you in the chat", root=True, call="tell", args={"text": text}, soft=True))
    return todo
