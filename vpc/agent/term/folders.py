"""Where a new terminal can begin: the folders used last, the projects, home. After a restart of the PC the terminals are
gone, and these folders are what is left of them."""
import os
import threading
from pathlib import Path

from projects import list_projects  # the bot's own module: which folders count as projects

from ..config import read_json, write_json

MOST = 12
_noting = threading.Lock()              # two new terminals at once must not lose each other's folder


def _file(state_dir: str) -> str:
    return f"{state_dir}/terms.json"


def _recent(state_dir: str) -> list[str]:
    found = read_json(_file(state_dir), {})
    recent = found.get("recent") if isinstance(found, dict) else None
    return [path for path in recent if isinstance(path, str)] if isinstance(recent, list) else []


def remember(state_dir: str, folder: str) -> None:
    folder = os.path.normpath(folder)
    with _noting:
        write_json(_file(state_dir), {"recent": [folder, *(path for path in _recent(state_dir) if path != folder)][:MOST]})


def _says_itself(path: str) -> bool:
    """A name that is no UTF-8 cannot go through JSON and come back."""
    return path.isascii() or path.encode("utf-8", "surrogateescape") == path.encode("utf-8", "replace")


def folders(state_dir: str, roots: list[str]) -> dict:
    projects = []
    for root in roots:
        try:
            projects += [{"name": name, "path": os.path.join(root, name)} for name in list_projects(Path(root))]
        except OSError:                 # not there, or closed to him
            continue
    return {"home": os.path.expanduser("~"),
            "recent": [path for path in _recent(state_dir) if _says_itself(path) and os.path.isdir(path)],
            "projects": [row for row in projects if _says_itself(row["path"])]}
