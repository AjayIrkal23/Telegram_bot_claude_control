"""What he switched off by hand, stopped and disabled, and what a run says and leaves alone about it (contracts 28.6).
A run that only looks after the programs or changes one thing leaves it off and says how to start it; `--repair` starts
the two services, and the runs whose purpose is the bot start the bot."""
from .want import CHANGES

START = "sudo systemctl enable --now claude-rc-bot"
SERVICES = (("vpc-root", "the root service", "sudo systemctl enable --now vpc-root"),
            ("vpc-agent", "your service", "systemctl --user enable --now vpc-agent"))
KEEPS = ("update", "back", *CHANGES)      # they leave a service off that he switched off


def off(had) -> bool:
    """Disabled and not running. One that only died is still enabled; one that nobody noted counts as on."""
    return bool(had) and not had["enabled"] and not had["active"]


def in_place(facts: dict) -> bool:
    """Whether the unit of before is there and not ours: a first setup, `--golive`, or a run after the new bot did not
    live."""
    running = facts.get("bot") or {}
    return bool(running) and not str(running.get("folder", "")).startswith("/opt/vpc")


def staging(kind: str, answers: dict, facts: dict) -> bool:
    return kind != "golive" and bool(answers.get("staging") or (facts.get("installed") or {}).get("staging"))


def services_left(kind: str, facts: dict) -> list[str]:
    now = facts.get("services_now") or {}
    return [name for name, _, _ in SERVICES if kind in KEEPS and off(now.get(name))]


def bot_left(kind: str, test: bool, facts: dict) -> bool:
    """Whether the run leaves the bot of this PC alone: a test setup, a new server line and a new join do not touch what
    the outside sees; `--bot-back` was his choice; and nothing goes over a unit of his that he switched off."""
    if test or kind in ("change:server", "change:join"):
        return True
    if kind in ("new", "golive", "change:bot"):
        return False
    return bool((facts.get("installed") or {}).get("bot_back")) \
        or in_place(facts) and off(facts.get("old_bot_now"))


def lines(kind: str, test: bool, facts: dict) -> list[dict]:
    """What the end of a run says of what stays off: {"text", "copy"} each."""
    if kind not in (*KEEPS, "new", "golive", "repair"):
        return []
    out = []
    if left := [one for one in SERVICES if one[0] in services_left(kind, facts)]:
        whose = " and ".join(one[1] for one in left)
        command = " && ".join(one[2] for one in left)
        stays, them = ("stays", "it") if len(left) == 1 else ("stay", "them")
        text = f"{whose[0].upper()}{whose[1:]} {stays} switched off. To start {them}: {command}"
        out.append({"text": text, "copy": command})
    old = in_place(facts)
    had = facts.get("old_bot_now" if old else "our_bot_now")
    started = not bot_left(kind, test, facts) and (old or kind in ("new", "golive"))
    if had and not had["active"] and not started and not facts.get("bot_runs_now"):
        who = "Your old bot" if old else "The bot of this program"
        how = "stays switched off" if off(had) else "does not run"
        out.append({"text": f"{who} {how}. To start it: {START}.", "copy": START})
    return out
