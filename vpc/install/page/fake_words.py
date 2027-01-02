"""The sentences that somebody has to see on the pages once, read out of the program itself: a new one is missed until a
state of vpc/web/qa/states/setup.mjs shows it, or vpc/web/qa/exempt/setup.json says why no page can. Not shipped."""
import ast
import inspect
import re

from vpc.common import passwords
from vpc.install import (
    answering,
    aptcalls,
    botcheck,
    checks,
    facts,
    installed,
    line,
    plan,
    probes,
    questions,
    reach,
    remote,
    run,
    screenprobe,
    second,
    setup,
    shown,
    telegram,
    values,
    verify,
    web,
)
from vpc.root.auth import pin

FROM = (questions, checks, values, answering, installed, shown, verify, reach, setup, plan.groups, facts.refusal,
        facts.refusal_of_root, probes, screenprobe, botcheck, line, remote, passwords, pin.rules, run, aptcalls,
        second, telegram, web)
FIRST = re.compile(r"[A-Z{✓“\d]")


def _text(node) -> str | None:
    if isinstance(node, ast.Constant) and isinstance(node.value, str):
        return node.value
    if isinstance(node, ast.JoinedStr):
        return "".join(one.value if isinstance(one, ast.Constant) else "{}" for one in node.values)
    return None


def _walk(node, found: list) -> None:
    body = getattr(node, "body", None)
    first = body[0] if isinstance(body, list) and body else None
    for one in ast.iter_child_nodes(node):
        if one is first and isinstance(one, ast.Expr):          # a docstring
            continue
        said = _text(one)
        if said is None:
            _walk(one, found)
        elif FIRST.match(said) and " " in said and len(re.findall(r"[a-z]{2,}", said)) > 1 and "<" not in said:
            found.append(said.strip())


def wanted() -> dict:
    """The place in the program -> its sentences; `{}` stands for what is filled in."""
    out = {}
    for one in FROM:
        found: list = []
        tree = ast.parse(inspect.getsource(one))
        _walk(tree if inspect.ismodule(one) else tree.body[0], found)
        out[one.__name__.removeprefix("vpc.")] = list(dict.fromkeys(found))
    return out


if __name__ == "__main__":
    for place, rows in wanted().items():
        print(place, *rows, sep="\n  ")
