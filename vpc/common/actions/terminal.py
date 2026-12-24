"""Terminals: the user's (term.*) and root terminals of vpc-root (term.root.*)."""
from . import action as a

_SIZE = {"cols": "int(10..500)", "rows": "int(5..300)"}
_ID = {"id": "str(12)"}
_LOOKS = ("attach", "history")                  # root ones that leave no audit line; `paste` as root does
# a new root terminal asks for finger or PIN each time: it can do whatever a D action does. {root}: registry.for_pc
_NEW_ROOT = {"level": "D", "ask": "hold", "before": "Open a new {root} terminal on {pc}? It can do anything there."}

_TERMS = [
    a("term.new", "U/A", "New terminal", "terminal",
      {"folder": "path?", "title": "str(60)?"} | _SIZE, "shell console command"),
    a("term.attach", "U/A", "Open a terminal", "terminal", _ID | _SIZE, "shell attach", log=False),
    a("term.history", "U/A", "Terminal history", "terminal", _ID | {"lines": "int(1..10000)"}, "scrollback",
      log=False),
    a("term.paste", "U/A", "Paste into a terminal", "terminal", _ID | {"text": "str(1000000)"}, "send text",
      log=False),
    a("term.rename", "U/A", "Rename a terminal", "terminal", _ID | {"title": "str(60)"}, "name"),
    a("term.close", "U/A", "Close a terminal", "terminal", _ID | {"everything": "bool"}, "end kill", ask="tap",
      before="Close {title} on {pc}? What runs in it stops."),
]


def _as_root(entry: dict) -> dict:
    name = entry["id"].removeprefix("term.")
    own = _NEW_ROOT if name == "new" else {}
    return entry | {"id": f"term.root.{name}", "level": "R", "by": "R", "args": dict(entry["args"]),
                    "title": f"{entry['title']} (root)", "log": name not in _LOOKS} | own


ACTIONS = [a("term.folders", "U/A", "Folders for a new terminal", "terminal", words="projects home", log=False),
           *_TERMS, *map(_as_root, _TERMS)]
