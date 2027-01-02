"""The files of a project, relative to its folder: the same list for "Find file" and for the search (contracts 23.2)."""
import json
import os
import stat
from collections.abc import Iterator

from ...common.files.paths import absolute, errors
from ...common.protocol import VpcError
from . import git
from .project import is_repository

PRUNE = {".git", "node_modules", ".cache", ".venv", "__pycache__", "dist", "build", ".next"}
MOST = 50_000
ROOM = 6 * 1024 * 1024                  # letters of all names together, so that the answer fits into a message
DEEP = 4                                # repositories inside repositories


def _walk(root: str) -> Iterator[str]:
    for folder, folders, names in os.walk(root):
        folders[:] = sorted(name for name in folders if name not in PRUNE)
        for name in sorted(names):
            yield os.path.relpath(os.path.join(folder, name), root)


def _tracked(root: str, deep: int) -> Iterator[str]:
    code, out = git.run(root, "ls-files", "-co", "--exclude-standard", "-z")
    if code:
        raise VpcError("failed", "git cannot read this folder.", {"reason": "failed"})
    for name in dict.fromkeys(os.fsdecode(out).split("\0")):       # a file in conflict is named three times
        if not name:
            continue
        try:
            mode = os.lstat(os.path.join(root, name)).st_mode
        except OSError:
            continue                    # deleted, but not yet for git
        if not stat.S_ISDIR(mode):
            yield name
        elif deep and is_repository(os.path.join(root, name)):     # a submodule, or a repository that nobody added
            for inner in files(os.path.join(root, name), deep - 1):
                yield os.path.join(name, inner)


def files(root: str, deep: int = DEEP) -> Iterator[str]:
    """Where git does not read a folder, or is not there, the plain walk does."""
    if is_repository(root):
        try:
            yield from _tracked(root, deep)
            return
        except VpcError as error:
            if error.code == "timeout":
                raise
    yield from _walk(root)


def names(root: str) -> dict:
    root = os.path.normpath(absolute(root))
    with errors():
        os.scandir(root).close()
    found, room = [], ROOM
    for name in files(root):
        if len(found) == MOST or room < 0:
            return {"names": found, "more": True}
        if name.isascii() or name.encode("utf-8", "replace") == os.fsencode(name):      # else nobody can ask for it by name
            found.append(name)
            room -= len(json.dumps(name))           # it writes some signs with six letters, and an emoji with twelve
    return {"names": found, "more": False}
