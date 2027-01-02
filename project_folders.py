"""The folders of projects of this PC (PROJECTS_ROOT), by the names that a button and a session carry. A part of `agent.py`."""
from __future__ import annotations

import asyncio
from pathlib import Path

import chatfiles
import sessions
from projects import list_projects, resolve_project, roots


class Unreadable(Exception):
    """A folder of projects that is there and cannot be read (a network disk that fails). The pages say the sentence; what the
    system said, its cause, goes into the log of the PC only."""

    def __init__(self, root: Path):
        super().__init__(f"{chatfiles.pc_name()} could not read the folders of your projects.")
        self.folder = str(root)


async def _listed(root: Path) -> list[str]:
    try:
        return await asyncio.to_thread(list_projects, root)
    except OSError as error:
        raise Unreadable(root) from error


def called(root: Path) -> str:
    """The shortest end of the path of `root` that no other folder of projects has too: `work`, or `a/work` beside `b/work`."""
    others = roots()
    for length in range(1, len(root.parts)):
        end = root.parts[-length:]
        if sum(r.parts[-length:] == end for r in others) == 1:
            return "/".join(end)
    return str(root)


async def projects() -> dict:
    """Projects of the first root by their name, those of the others as `<root>/<name>`. In a thread: a network disk may not answer."""
    first, *others = roots()
    names = await _listed(first)
    for root in others:
        names += [f"{called(root)}/{n}" for n in await _listed(root) if root / n not in roots()]
    return {"root": " and ".join(map(str, roots())), "names": names}


async def folder(name: str = "") -> dict | None:
    """The folder of a project, or the home folder without a name. None: there is no such project (any more)."""
    where, _, leaf = name.rpartition("/")
    root = next((r for r in roots()[1:] if called(r) == where), None) if where else roots()[0]
    try:
        path = await asyncio.to_thread(resolve_project, root, leaf) if name and root else Path.home() if not name else None
    except ValueError:
        path = None
    if path is None:
        return None
    session = await sessions.find(path)
    return {"path": str(path), "running": bool(session and not session.dead)}


def label(path: str) -> str:
    """What a page calls the folder: its own name, and in front of it that of its root while two roots end in the same one."""
    here = Path(path)
    if here == Path.home():
        return "Home folder"
    twins = [r for r in roots() if r.name == here.parent.name]
    return f"{called(here.parent)}/{here.name}" if len(twins) > 1 and here.parent in twins else here.name
