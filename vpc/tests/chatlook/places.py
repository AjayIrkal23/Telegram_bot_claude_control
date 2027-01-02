"""What there is to press and to read in the chat, read out of the bot's code: every call that makes a button, every kind of ROUTES,
every command, every message of vpc-root (`Notices` with its bases) and every sentence of the listener (listen_tell.py). Nothing is
typed here, so a new button or message cannot be left out."""
from __future__ import annotations

import ast
import inspect
import re
import textwrap
from functools import lru_cache
from pathlib import Path

import listen_tell
from vpc.root.notices import Notices

BOT = Path(__file__).resolve().parents[3]
MAKERS = {"button", "link", "web", "copy", "Btn", "InlineKeyboardButton", "in_app", "back", "pager"}
# What a button is made with: the call inside one of these is not the place, its caller is.
HELPERS = {"button", "link", "web", "copy", "back", "pager", "in_app"}
MODULES = ("V", "views")
TESTS = ("test_", "fake", "chatrules", "conftest", "leftovers", "listensim", "listenrig", "listen_stand", "listen_faults")


def bot_files() -> list[Path]:
    return sorted(f for f in BOT.glob("*.py") if not f.name.startswith(TESTS))


def _name(call: ast.Call, own: set[str]) -> str | None:
    """`own`: the makers that a bare name means in this file: a `back()` or `link()` of its own is not a button."""
    func = call.func
    if isinstance(func, ast.Name):
        return func.id if func.id in own else None
    if isinstance(func, ast.Attribute) and isinstance(func.value, ast.Name) and func.value.id in MODULES and func.attr in MAKERS:
        return func.attr
    return None


def button_sites(path: Path) -> list[dict]:
    """Each call that makes a button, as file#function/maker[n] with the lines that it stands on."""
    found, counts, tree = [], {}, ast.parse(path.read_text(encoding="utf-8"))
    imported = {a.asname or a.name for n in ast.walk(tree) if isinstance(n, ast.ImportFrom) and n.module == "views" for a in n.names}
    own = MAKERS if path.name == "views.py" else (imported & MAKERS) | {"Btn", "InlineKeyboardButton", "in_app"}

    def visit(node, function: str) -> None:
        if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)):
            function = node.name
        if isinstance(node, ast.Call) and (name := _name(node, own)):
            stem = f"{path.name}#{function}/{name}"
            n = counts.get(stem, 0)
            counts[stem] = n + 1
            found.append({"place": f"{stem}[{n}]", "file": path.name, "function": function, "from": node.lineno, "to": node.end_lineno,
                          "name": ast.unparse(node.args[0])[:60] if node.args else name})
        for child in ast.iter_child_nodes(node):
            visit(child, function)

    visit(tree, "module")
    return found


@lru_cache
def sites() -> tuple:
    return tuple(site for path in bot_files() for site in button_sites(path))


def notices() -> list[str]:
    """The methods of Notices, also those of its bases, that send him something: a message or a notification."""
    classes = [ast.parse(textwrap.dedent(inspect.getsource(one))).body[0] for one in Notices.__mro__[:-1]]
    methods = [f for c in classes for f in c.body if isinstance(f, ast.FunctionDef) and not f.name.startswith("_") and f.name != "say"]
    return [f.name for f in methods if any(_sends(n) for n in ast.walk(f))]


def sentences() -> dict[str, str]:
    """What the listener says beside the panel: the names of its sentences and their text, with {…} where a PC or a host stands."""
    return {name: text for name, text in vars(listen_tell).items()
            if name.isupper() and isinstance(text, str) and re.match(r"[A-Z{]", text) and text.endswith((".", "?"))}


def popups() -> list[str]:
    """Every sentence that the bot shows as a popup over the chat; what is put together at the tap is seen in the walk."""
    found: dict[str, None] = {}
    for path in bot_files():
        for node in ast.walk(ast.parse(path.read_text(encoding="utf-8"))):
            if isinstance(node, ast.Call) and getattr(node.func, "attr", getattr(node.func, "id", "")) in ("toast", "popup", "say", "_ask"):
                texts = [n.value for one in node.args for n in ast.walk(one) if isinstance(n, ast.Constant) and isinstance(n.value, str)]
                found |= {text: None for text in texts if re.fullmatch(r"[A-Z].* .*[.?]", text)}
    return list(found)


def _sends(node) -> bool:
    if not (isinstance(node, ast.Call) and isinstance(node.func, ast.Attribute)):
        return False
    first = node.args[0].value if node.args and isinstance(node.args[0], ast.Constant) else None
    return node.func.attr in ("say", "_push") or (node.func.attr == "_put" and first == "sendMessage")


def listed(routes, commands) -> list[dict]:
    """qa/out/chat/list.json (contracts 30.6)."""
    item = lambda place, kind, name, file: {"place": place, "kind": kind, "name": name, "file": file}
    return [
        *(item(s["place"], "control", s["name"], s["file"]) for s in sites()),
        *(item(f"route:{kind}", "page", kind, "bot.py") for kind in [*routes, "fg", "vpc"]),
        *(item(f"command:/{name}", "control", f"/{name}", "menu.py") for name, _ in commands),
        *(item(f"notice:{name}", "message", name, "vpc/root/notices.py") for name in notices()),
        *(item(f"said:{name}", "message", name, "listen_tell.py") for name in sentences()),
        *(item(f"popup:{text}", "message", text, "") for text in popups()),
    ]
