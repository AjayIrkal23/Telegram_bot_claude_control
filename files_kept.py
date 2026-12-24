"""The questions about files that wait for his answer. They lie on the disk (`chatfiles.keep_files`), so a question is good after a restart, and on
the other PC too, which gets a copy: its bot may be the one that hears the tap.

{"id", "by": the PC whose bot has it, "state", "files": [{"file_id", "name", "size", "kind", "at", "message", "saved"?, "why"?}], "target"?,
"panel"?}. `state`: new (he has not seen it yet), asked, busy (on the way into a folder), partly (some did not arrive), done.
"""
from __future__ import annotations

from contextlib import suppress

import assist
import chatfiles
import files_views
import views
from panel import Panel, background
from pcs import PCS, Pc

ASK = 8  # seconds that a PC has for the answer


def open_one(chat: int) -> dict | None:
    """The question of this bot that he has not answered yet: files that come now join it."""
    me = assist.here().name
    found = [q for of, q in chatfiles.questions() if of == chat and q["by"] == me and q["state"] in ("new", "asked")]
    return found[-1] if found else None


def change(chat: int, question: str, **fields) -> dict | None:
    """Read and written in one go: files may have joined the question since the caller has looked."""
    q = chatfiles.kept_files(chat, question)
    if q:
        chatfiles.keep_files(chat, q := q | fields)
    return q


def share(chat: int, q: dict) -> None:
    async def tell(pc: Pc) -> None:
        with suppress(Exception):
            await pc.call("keep_files", ASK, chat=chat, question=q)
    for pc in PCS:
        if not pc.here:
            background(tell(pc))


async def find(chat: int, question: str) -> dict | None:
    """The question behind a button; the bot of another PC may have asked it."""
    if q := chatfiles.kept_files(chat, question):
        return q
    for pc in PCS:
        with suppress(Exception):
            if q := None if pc.here else await pc.call("kept_files", ASK, chat=chat, question=question):
                chatfiles.keep_files(chat, q)
                return q
    return None


async def strike(chat: int, question: str, pc: Pc) -> None:
    """Takes out what the bot of `pc` has dealt with while it was the one that listened."""
    other = None if pc.here else await pc.call("kept_files", ASK, chat=chat, question=question)
    q = chatfiles.kept_files(chat, question)
    if q and other and other["by"] != q["by"] and other["state"] in ("busy", "partly", "done"):
        gone = [f["message"] for f in other["files"]]
        chatfiles.keep_files(chat, q | {"files": [f for f in q["files"] if f["message"] not in gone]})


def waits(panel: Panel, q: dict) -> None:
    """The button on the first page that leads back to the question, for when he goes elsewhere before he answers."""
    if good := [f for f in q["files"] if not files_views.large(f)]:
        panel.waits = [f"{files_views.files(len(good))}: where to?", f"fq:{views.tag(assist.here().name)}:{q['id']}"]


def answered(panel: Panel, question: str) -> None:
    if panel.waits and panel.waits[1].endswith(question):
        panel.waits = None
