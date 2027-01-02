"""Does it work (install.md 1, step 10)? A service that does not start is a reason to put back; a server, Telegram or
Let's Encrypt out of reach is a note. An update is judged by what worked before it."""
from ..do import Do
from .want import want


def _ids(w, facts: dict) -> list[str]:
    if not w.app:
        return []
    ids = ["root", "agent", "front", "cert", "page"]
    return ids + (["screen"] if facts.get("desktop") == "gnome" else [])


def before(answers: dict, facts: dict, release) -> list[Do]:
    """What works now, so that only that counts afterwards."""
    w = want(answers, facts, release)
    if w.kind == "new":
        return []
    ids = [one for one in _ids(w, facts) if one in ("root", "agent", "page")]
    ids += [] if w.staging else ["bot"]
    return [Do(f"Looking whether '{one}' works now", call="check", soft=True,
               args={"id": one, "seconds": 5, "when": "before"}) for one in ids]


def do(answers: dict, facts: dict, release) -> list[Do]:
    w = want(answers, facts, release)
    fatal = ("root", "agent") if w.kind == "new" else ("root", "agent", "page")
    says = {"root": "Does the root service run?", "agent": "Does your service run?",
            "front": "Does your server let this PC in?", "cert": "Has the address a certificate?",
            "page": "Does the app open?", "screen": "Can the screen be shown?"}
    # setup.json keeps the version before until the last step: the page is held against the one that was just put in
    new = {"page": {"build": w.build}} if w.copies else {}
    return [Do(says[one], call="check", args={"id": one, "seconds": 60, "fatal": one in fatal, **new.get(one, {})},
               timeout=90, soft=one not in fatal) for one in _ids(w, facts)]
