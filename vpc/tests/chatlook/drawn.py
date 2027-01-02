"""Which lines of the page functions have run. A sentence whose line no walk reaches is one that nobody has looked at, so a new state of a
page cannot be left out either."""
from __future__ import annotations

import ast
import importlib
from pathlib import Path
from types import CodeType

from places import bot_files

NAME = "_line_that_ran"


def page_files() -> list[Path]:
    return [path for path in bot_files() if path.stem.endswith("views") or path.stem == "vpc_plain"]


def _marked(tree: ast.Module) -> set[int]:
    """Puts a call with its number before every statement of every function; returns the numbers."""
    numbers = set()
    for function in [node for node in tree.body if isinstance(node, ast.FunctionDef)]:
        for node in list(ast.walk(function)):
            for part in ("body", "orelse", "finalbody"):
                lines = getattr(node, part, None)
                if not isinstance(lines, list):
                    continue
                new = []
                for line in lines:
                    if not (isinstance(line, ast.Expr) and isinstance(line.value, ast.Constant)):       # a docstring draws nothing
                        numbers.add(line.lineno)
                        call = ast.Expr(ast.Call(ast.Name(NAME, ast.Load()), [ast.Constant(line.lineno)], []))
                        new.append(ast.copy_location(call, line))
                    new.append(line)
                setattr(node, part, new)
    ast.fix_missing_locations(tree)
    return numbers


class Lines:
    """The page functions get the same code with a mark on each line, so every module that has imported them already uses it."""

    def __init__(self):
        self.ran: dict[str, set[int]] = {}
        self.all: dict[str, dict[int, str]] = {}

    def watch(self, monkeypatch, files: list[Path] | None = None) -> None:
        for path in files or page_files():
            source = path.read_text(encoding="utf-8")
            tree, text = ast.parse(source), source.splitlines()
            names = {number: node.name for node in tree.body if isinstance(node, ast.FunctionDef) for number in range(node.lineno, node.end_lineno + 1)}
            self.all[path.name] = {n: f"{path.name}#{names[n]}: {text[n - 1].strip()}" for n in _marked(tree)}
            module = importlib.import_module(path.stem)
            codes = [c for c in compile(tree, str(path), "exec").co_consts if isinstance(c, CodeType)]
            monkeypatch.setitem(vars(module), NAME, self.ran.setdefault(path.name, set()).add)
            for code in codes:
                monkeypatch.setattr(getattr(module, code.co_name), "__code__", code)

    def missing(self) -> list[str]:
        return [words for name, lines in self.all.items() for number, words in sorted(lines.items()) if number not in self.ran[name]]
