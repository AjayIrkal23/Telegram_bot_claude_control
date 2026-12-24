"""The two texts behind "what changed in this file" (`code.diff`, contracts 23.3). Never `git diff`: a repository can name a
program for that. The page compares them."""
import os

from ...common.files.paths import absolute, shown
from ...common.protocol import VpcError
from ..outbox import dump
from . import git, status
from .project import root_of
from .text import LIMIT, ROOM, decode, large, read


def _blob(root: str, name: str) -> str | None:
    code, size = git.run(root, "cat-file", "-s", name)
    if code:
        return None                     # not in that commit, or there is no commit yet
    if int(size) > LIMIT:
        raise large(int(size))
    code, data = git.run(root, "cat-file", "blob", name)
    return None if code else decode(data)       # a submodule is no blob


def _now(path: str) -> str | None:
    if os.path.islink(path):
        return os.readlink(path)        # git keeps where it leads, not what lies there
    try:
        return decode(read(path)[0])
    except VpcError as error:
        if error.code == "not_found":
            return None
        raise


def diff(path: str, base: str, roots: list[str]) -> dict:
    path = os.path.normpath(absolute(path))
    root, repository = root_of(path, roots)
    if not repository:
        raise VpcError("refused", "There is no repository here.", {"reason": "none"})
    name = os.path.relpath(path, root)
    if base == "index":
        old, source = _blob(root, f":0:{name}"), None
    else:
        source = next((row.get("from") for row in status.look(root)["rows"] if row["path"] == shown(name)), None)
        old = _blob(root, f"HEAD:{source or name}")
    new = _now(path)
    if len(dump(old)) + len(dump(new)) > ROOM:
        raise large(max(len(old or ""), len(new or "")))
    return {"old": old, "new": new, **({"from": source} if source else {})}
