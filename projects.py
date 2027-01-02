"""The project folders of a PC (the direct sub-directories of the folders of PROJECTS_ROOT, default ~/CODE_FILES) and the command
that starts claude in one."""
from __future__ import annotations

import os
import shlex
from pathlib import Path


def roots() -> list[Path]:
    """The folders whose direct children are the projects: PROJECTS_ROOT, several with `:` between them."""
    return [Path(p) for p in (os.environ.get("PROJECTS_ROOT") or str(Path.home() / "CODE_FILES")).split(":") if p]


def list_projects(root: Path) -> list[str]:
    """Sorted (case-insensitive) visible directory names directly under root. A root that is not there, or may not be read, has none."""
    try:
        # os.path.isdir: up to Python 3.13 Path.is_dir() raises on a link into a folder that may not be searched, and takes the whole list along
        return sorted((p.name for p in root.iterdir() if os.path.isdir(p) and not p.name.startswith(".")), key=str.lower)
    except (FileNotFoundError, NotADirectoryError, PermissionError):
        return []


def resolve_project(root: Path, name: str) -> Path:
    """Path of project `name`, refusing anything that is not a direct child directory of root
    (no '..', no slashes, no symlink escaping root)."""
    if not name or "/" in name or name in (".", ".."):
        raise ValueError(f"bad project name: {name!r}")
    path = (root / name).resolve()
    if path.parent != root.resolve() or not path.is_dir():
        raise ValueError(f"not a project folder: {name!r}")
    return path


def claude_cmd() -> list[str]:
    """--spawn preset: without it the first run of each project stops at an interactive "same-dir or worktree?" prompt.
    No --no-create-session-in-dir: the server pre-creates one chat session, so there is something to type in at once."""
    return shlex.split(os.environ.get("CLAUDE_CMD") or "claude remote-control --spawn same-dir")


def resume_cmd(chat_id: str, name: str) -> list[str]:
    """claude_cmd()'s flags (--permission-mode …) on the interactive claude with Remote Control on:
    `remote-control` and its --spawn only apply to the standalone server."""
    program, *flags = claude_cmd()
    args, it = [], iter(flags)
    for a in it:
        if a == "--spawn":
            next(it, None)
        elif a != "remote-control" and not a.startswith("--spawn="):
            args.append(a)
    return [program, *args, "--resume", chat_id, f"--remote-control={name}"]
