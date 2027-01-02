"""What of the files needs the desktop session of the user and so is not in vpc/common/files (ui-terminal-files.md 2): the
places at the top of the tab, the trash, pictures of files. `areas/files.py` wires it into the agent."""
import asyncio
import os
import weakref
from urllib.parse import quote

_turns: "weakref.WeakKeyDictionary[object, dict]" = weakref.WeakKeyDictionary()


def uri(path: str) -> str:
    """As GLib writes a file's address: in its errors and in the names of the desktop's thumbnails."""
    return "file://" + quote(os.fsencode(path), safe="/!$&'()*+,=:@")


def turn(app, kind: str, at_once: int = 1) -> asyncio.Semaphore:
    """Who may do `kind` now. One for each running agent, because a semaphore belongs to the loop that waits for it."""
    return _turns.setdefault(app, {}).setdefault(kind, asyncio.Semaphore(at_once))
