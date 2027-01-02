"""Which project a path belongs to (contracts 23.1)."""
import os

from ...common.files.paths import absolute, shown


def is_repository(folder: str) -> bool:
    """A `.git` that git itself would take: a folder with a HEAD, or the file of a second worktree or a submodule."""
    git = os.path.join(folder, ".git")
    return os.path.isfile(git) or os.path.lexists(os.path.join(git, "HEAD"))


def _of_his_projects(own: str, roots: list[str]) -> str:
    """The nearest folder, `own` or one above it, that stands directly in a root and is no hidden one, as the bot's
    `projects.list_projects` counts them; else `own`. By where the folders lead: girni's ~/CODE_FILES is a link into
    ~/Documents, which is a root too."""
    heads = {os.path.realpath(root) for root in roots}
    folder = own
    while folder != os.path.dirname(folder):
        above, name = os.path.split(folder)
        if not name.startswith(".") and os.path.realpath(above) in heads:
            return folder
        folder = above
    return own


def root_of(path: str, roots: list[str]) -> tuple[str, bool]:
    """(folder of the project, whether it is a repository): the nearest folder above with a .git, else the entry of his
    projects in which it lies, else its own folder."""
    path = os.path.normpath(absolute(path))
    own = folder = path if os.path.isdir(path) else os.path.dirname(path)
    while True:
        if is_repository(folder):
            return folder, True
        if folder == os.path.dirname(folder):
            return _of_his_projects(own, roots), False
        folder = os.path.dirname(folder)


def project(path: str, roots: list[str]) -> dict:
    root, git = root_of(path, roots)
    return {"root": shown(root), "name": shown(os.path.basename(root)) or root, "git": git}
