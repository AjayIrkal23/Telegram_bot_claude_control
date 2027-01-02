"""What git says of a project (topic `git`, contracts 10.4 and 23.3)."""
import os

from ...common.files.paths import shown
from ...common.protocol import VpcError
from . import git
from .project import root_of

MOST = 2000
# --ignore-submodules=dirty: git would else ask each submodule for its own status, and that one has settings of its own
_ARGS = ("status", "--porcelain=v2", "--branch", "-z", "--untracked-files=normal", "--ignored=matching",
         "--ignore-submodules=dirty")
_STATES = (("MERGE_HEAD", "merging"), ("rebase-merge", "rebasing"), ("rebase-apply", "rebasing"),
           ("CHERRY_PICK_HEAD", "cherry-picking"), ("REVERT_HEAD", "reverting"), ("BISECT_LOG", "bisecting"))


def _text(name: bytes) -> str:
    return shown(os.fsdecode(name))


def parse(out: bytes, text=_text) -> dict:
    """`rows` and `ignored` with every path; `head` holds what the lines with # say. text: how a name is written."""
    head, rows, ignored = {}, [], []
    fields = iter(out.split(b"\0"))
    for line in fields:
        kind, _, rest = line.partition(b" ")
        if kind == b"#":
            name, _, value = rest.partition(b" ")
            head[name.decode()] = value.decode("utf-8", "replace")
        elif kind in (b"1", b"2"):
            # XY sub mH mI mW hH hI [score] path; a renamed one has its old name in the next field
            parts = rest.split(b" ", 7 if kind == b"1" else 8)
            row = {"path": text(parts[-1]), "index": chr(parts[0][0]), "work": chr(parts[0][1])}
            if kind == b"2":
                row["from"] = text(next(fields, b""))
            rows.append(row)
        elif kind == b"u":
            rows.append({"path": text(rest.split(b" ", 9)[-1]), "index": "U", "work": "U"})
        elif kind == b"?":
            rows.append({"path": text(rest), "index": ".", "work": "?"})
        elif kind == b"!":
            ignored.append(text(rest))
    return {"head": head, "rows": rows, "ignored": ignored}


def _folder(root: str) -> str:
    """The folder that git keeps for this worktree: `.git` itself, or where that file points."""
    path = os.path.join(root, ".git")
    try:
        with open(path, encoding="utf-8", errors="surrogateescape") as file:
            line = file.readline(4096)
    except OSError:
        return path
    return os.path.join(root, line.removeprefix("gitdir:").strip())


def state(root: str) -> str | None:
    folder = _folder(root)
    return next((word for name, word in _STATES if os.path.lexists(os.path.join(folder, name))), None)


def look(root: str, text=_text) -> dict:
    """text: `os.fsdecode` gives each name as git can be asked for it again; the page gets what can be shown."""
    code, out = git.run(root, *_ARGS)
    if code:
        raise VpcError("failed", "git cannot read this folder.", {"reason": "failed"})
    return parse(out, text)


def _facts(head: dict) -> dict:
    detached = head.get("branch.head") == "(detached)"
    ahead, _, behind = head.get("branch.ab", "+0 -0").partition(" ")
    facts = {"branch": head.get("branch.oid", "")[:8] if detached else head.get("branch.head", ""), "detached": detached,
             "ahead": int(ahead), "behind": abs(int(behind))}
    return facts | ({"upstream": head["branch.upstream"]} if "branch.upstream" in head else {})


def topic(path: str, roots: list[str]) -> dict:
    root, repository = root_of(path, roots)
    if not repository:
        return {"root": None, "why": "none"}
    try:
        found = look(root)
    except VpcError as error:
        why = error.extra.get("reason")
        return {"root": None, "why": why if why in ("no_git", "not_yours") else "failed"}
    now = state(root)
    return {"root": shown(root), **_facts(found["head"]), **({"state": now} if now else {}),
            "rows": found["rows"][:MOST], "ignored": found["ignored"][:MOST], "more": len(found["rows"]) > MOST}
