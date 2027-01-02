"""The units of the root service and the agent (install.md 1, step 7). The filled-in text is checked by systemd
before it is put in place."""
from dataclasses import replace

from ..do import Do
from .switched import services_left
from .want import emptied, put, want


def fill(release, name: str, w, facts: dict) -> str:
    text = release.path("systemd/" + name).read_text("utf-8")
    # where no Face Guard runs, the agent must not ask port 8765: whatever else answers there holds the input
    guard = "" if facts.get("face_guard") else "Environment=FACE_GUARD_URL="
    for place, value in (("@user@", w.user), ("@group@", w.group), ("@uid@", str(w.uid)), ("@home@", w.home),
                         ("@face_guard@", guard)):
        text = text.replace(place, value)
    return text


def service(say: str, name: str, do: str, back: str | tuple = "", user: bool = False) -> Do:
    def one(what: str, words: str, ways: tuple = ()) -> Do:
        return Do(words, root=not user, call="user_service" if user else "service",
                  args={"name": name, "do": what}, back=ways, timeout=150)

    backs = (back,) if isinstance(back, str) else back
    return one(do, say, tuple(one(what, f"{say}, on the way back") for what in backs if what))


def ours_was(facts: dict) -> dict:
    """Our bot as the run found it. Without one there, or in a journal that noted none: switched on."""
    return facts.get("our_bot_now") or {"enabled": True, "active": True}


def first(w, facts: dict) -> bool:
    """Whether no service of the app ran here before this run."""
    return w.kind == "new" or (facts.get("installed") or {}).get("form") != "app"


def before(answers: dict, facts: dict, release) -> list[Do]:
    """Does nothing on the way forward. Its way back runs after every file is back, and starts the services anew."""
    w = want(answers, facts, release)
    if w.kind == "new":
        return []
    back = []
    if not first(w, facts):     # each as the run found it: one that he had switched off stays off (28.6)
        for name, whose, user in (("vpc-root", "the root service", False), ("vpc-agent", "your service", True)):
            had = (facts.get("services_now") or {}).get(name) or {"enabled": True, "active": True}
            back.append(service(f"Starting {whose} anew", name, "restart", user=user) if had["active"]
                        else service(f"Stopping {whose} again", name, "stop", user=user))
            if not had["enabled"]:
                back.append(service(f"Ending the automatic start of {whose}", name, "disable", user=user))
    if not w.staging:           # ours only: a bot of before that was off would be started by this restart
        had = ours_was(facts)   # and what he had switched off is off again at the very end of the way back
        bot = [service("Starting the bot anew", "claude-rc-bot", "restart") if had["active"]
               else service("Stopping the bot again", "claude-rc-bot", "stop")]
        if not had["enabled"]:
            bot.append(service("Ending its start with the PC", "claude-rc-bot", "disable"))
        back += [replace(one, args=one.args | {"ours": True}) for one in bot]
    return [Do("Noting which services run", root=True, call="service",
               args={"name": "vpc-root", "do": "none"}, back=tuple(back))]


def do(answers: dict, facts: dict, release) -> list[Do]:
    w = want(answers, facts, release)
    if not w.app:
        return []
    agent = f"{w.home}/.config/systemd/user/vpc-agent.service"
    new = first(w, facts)
    todo = [Do("Setting up the root service", root=True, call="unit",
               args={"name": "vpc-root.service", "text": fill(release, "vpc-root.service", w, facts)},
               back=put("/etc/systemd/system/vpc-root.service"))]
    if new and not facts.get("linger"):     # before the first `systemctl --user`: without a session nothing answers it
        todo.append(Do("Keeping your services running after you sign out", root=True, call="linger",
                       args={"on": True},
                       back=(Do("Ending that again", root=True, call="linger", args={"on": False}),)))
    # a boot may have started a new unit before its restart step was reached, so `enable` ends its process too
    off = ("disable", "stop") if new else ""
    todo += [Do("Setting up the service of your user", call="user_unit",
                args={"name": "vpc-agent.service", "text": fill(release, "vpc-agent.service", w, facts)},
                back=put(agent, False) + emptied(w.home, facts.get("folders_missing") or [], ".config/systemd")),
             service("Starting the root service with the PC", "vpc-root", "enable", off),
             service("Starting the root service", "vpc-root", "restart", "stop" if new else ""),
             service("Starting your service with your sign-in", "vpc-agent", "enable", off, user=True),
             service("Starting your service", "vpc-agent", "restart", "stop" if new else "", user=True)]
    left = services_left(w.kind, facts)     # he switched it off by hand: its unit is written, nothing starts it
    return [one for one in todo if one.call not in ("service", "user_service") or one.args["name"] not in left]
