"""Which project a path belongs to (contracts 23.1)."""
import os
from pathlib import Path

from projects import list_projects  # the bot's own module: which folders count as projects

from ...common.files.paths import absolute, shown


def is_repository(folder: str) -> bool:
    """A `.git` that git itself would take: a folder with a HEAD, or the file of a second worktree or a submodule."""
    git = os.path.join(folder, ".git")
    return os.path.isfile(git) or os.path.lexists(os.path.join(git, "HEAD"))


def root_of(path: str, roots: list[str]) -> tuple[str, bool]:
    """(folder of the project, whether it is a repository): the nearest folder above with a .git, else the entry of his
    projects in which it lies, else its own folder."""
    path = os.path.normpath(absolute(path))
    own = folder = path if os.path.isdir(path) else os.path.dirname(path)
    while True:
        if is_repository(folder):
            return folder, True
        if folder == os.path.dirname(folder):
            break
        folder = os.path.dirname(folder)
    for root in map(os.path.normpath, roots):
        inside = os.path.relpath(own, root).split("/")[0] if own.startswith(root.rstrip("/") + "/") else ""
        if inside and inside in list_projects(Path(root)):
            return os.path.join(root, inside), False
    return own, False


def project(path: str, roots: list[str]) -> dict:
    root, git = root_of(path, roots)
    return {"root": shown(root), "name": shown(os.path.basename(root)) or root, "git": git}
