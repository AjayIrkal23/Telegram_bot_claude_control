"""The two texts behind "what changed in this file" (`code.diff`, contracts 23.3). Never `git diff`: a repository can name a
program for that. The page compares them."""
import os

from ...common.files.paths import absolute, shown
from ...common.protocol import VpcError
from ..outbox import dump
from . import git, status
from .project import is_repository, root_of
from .text import LIMIT, ROOM, decode, large, read


def _commit(name: str) -> str:
    """A repository inside is one commit for git, and this is what `git diff` says of it."""
    return f"Subproject commit {name}\n"


def _kept(root: str, name: str, base: str) -> str | None:
    """What git keeps under that name; None: nothing."""
    code, size = git.run(root, "cat-file", "-s", f":0:{name}" if base == "index" else f"HEAD:{name}")
    if code:                            # not there, no commit yet, or a commit that only the repository inside has
        of = ("ls-files", "-s") if base == "index" else ("ls-tree", "HEAD")
        code, out = git.run(root, "--literal-pathspecs", *of, "-z", "--", name)
        fields = b"" if code else out.partition(b"\t")[0].split()
        return _commit(fields[-2 if base == "index" else -1].decode()) if fields and fields[0] == b"160000" else None
    if int(size) > LIMIT:
        raise large(int(size))
    code, data = git.run(root, "cat-file", "blob", f":0:{name}" if base == "index" else f"HEAD:{name}")
    return None if code else decode(data)       # a folder is no blob


def _now(path: str, known: bool) -> str | None:
    """known: git has something of that name, so a folder there now has taken its place."""
    if os.path.islink(path):
        return os.readlink(path)        # git keeps where it leads, not what lies there
    if os.path.isdir(path):
        if is_repository(path):
            code, out = git.run(path, "rev-parse", "--verify", "-q", "HEAD")
            return None if code else _commit(out.decode().strip())
        if known:
            return None
    try:
        return decode(read(path)[0])
    except VpcError as error:
        if error.code == "not_found":
            return None
        raise


def diff(path: str, base: str, roots: list[str]) -> dict:
    path = os.path.normpath(absolute(path))
    root, repository = root_of(path, roots)
    if repository and root == path:     # a repository inside is one row among the changes of the one around it
        root, repository = root_of(os.path.dirname(path), roots)
    if not repository:
        raise VpcError("refused", "There is no repository here.", {"reason": "none"})
    name, source = os.path.relpath(path, root), None
    if base == "head":
        source = next((row.get("from") for row in status.look(root, os.fsdecode)["rows"] if row["path"] == name), None)
    old = _kept(root, source or name, base)
    new = _now(path, old is not None)
    if len(dump(old)) + len(dump(new)) > ROOM:
        raise large(max(len(old or ""), len(new or "")))
    return {"old": old, "new": new, **({"from": shown(source)} if source else {})}
