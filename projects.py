"""Project folders = the direct sub-directories of ROOT (default ~/CODE_FILES)."""
from __future__ import annotations

from pathlib import Path
from typing import TypeVar

T = TypeVar("T")


def list_projects(root: Path) -> list[str]:
    """Sorted (case-insensitive) visible directory names directly under root."""
    return sorted((p.name for p in root.iterdir() if p.is_dir() and not p.name.startswith(".")), key=str.lower)


def resolve_project(root: Path, name: str) -> Path:
    """Path of project `name`, refusing anything that is not a direct child directory of root
    (no '..', no slashes, no symlink escaping root)."""
    if not name or "/" in name or name in (".", ".."):
        raise ValueError(f"bad project name: {name!r}")
    path = (root / name).resolve()
    if path.parent != root.resolve() or not path.is_dir():
        raise ValueError(f"not a project folder: {name!r}")
    return path


def page(items: list[T], n: int, size: int) -> tuple[list[tuple[int, T]], int]:
    """(index, item) pairs of page n (clamped) and the page count."""
    pages = max(1, -(-len(items) // size))
    n = min(max(0, n), pages - 1)
    return list(enumerate(items))[n * size:(n + 1) * size], pages
