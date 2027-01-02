"""The questions about files that wait for his answer. They lie on the disk (`chatfiles.keep_files`), so a question is good after a restart. A PC
whose peer link stands gets a copy, because it may be the one that saves them; no PC asks another one how far it is.

{"id", "by": the PC that has it, "state", "files": [{"file_id", "name", "size", "kind", "at", "message", "saved"?, "why"?}], "target"?,
"panel"?, "given"?: [PCs that may have the files: a copy went there, or was to], "from"?: the PC whose copy it was, "away"?: it sent him to a PC
without a link, "news"?: he has not heard the end, "old"?: takes no more files, "origin"?: the PC whose copy came first, set here alone}. A "saved"
that a peer told of names that PC as "pc"; without it the file is where this PC has put it. `state`: new (he has not seen it yet), asked, busy (on
the way into a folder), partly (some did not arrive), done. `panel`: the message that shows them on their way. Files on their way out of a PC lie
here too, see files_out_ui.py.
"""
from __future__ import annotations

import asyncio
import re
from contextlib import suppress

import assist
import chatfiles
import files_views
import peerway
import views
from panel import Panel, background
from ui import pc_named

ASK = 8  # seconds that a PC has for the answer
TURNS: dict[str, asyncio.Lock] = {}     # PC -> whose copy is on its way there


def _text(most: int):
    return lambda value: type(value) is str and len(value) <= most


def _number(value) -> bool:
    return type(value) is int and value >= 0


def _flag(value) -> bool:
    return type(value) is bool


def _form(value, must: dict, may: dict) -> bool:
    checks = must | may
    return type(value) is dict and value.keys() >= must.keys() and all(k in checks and checks[k](v) for k, v in value.items())


NAME = _text(100)       # of a PC, and the key of a folder
SAVED = {"name": _text(1024), "folder": _text(8192), "size": _number}
FILE = {"file_id": _text(512), "name": _text(1024), "size": lambda v: v is None or _number(v),
        "kind": lambda v: v in ("document", *chatfiles.CALLED), "at": _number, "message": _number}
FILE_LATER = {"saved": lambda v: _form(v, SAVED, {"pc": NAME}), "why": _text(8192)}
QUESTION = {"id": lambda v: type(v) is str and bool(re.fullmatch("[0-9a-f]{8}", v)), "by": NAME,
            "state": lambda v: v in ("new", "asked", "busy", "partly", "done"),
            "files": lambda v: type(v) is list and len(v) <= 1000 and all(_form(f, FILE, FILE_LATER) for f in v)}
LATER = {"news": _flag, "old": _flag, "away": _flag, "from": NAME, "origin": NAME, "panel": lambda v: v is None or _number(v),
         "given": lambda v: type(v) is list and len(v) <= 20 and all(map(NAME, v)),
         "target": lambda v: type(v) is list and len(v) == 2 and all(map(NAME, v))}


def sound(q) -> bool:
    """A question about files that came in, in the form that is built here and in files_ui."""
    return _form(q, QUESTION, LATER)


def usable(q: dict) -> bool:
    """Whether a start of the bot can go on with a kept entry. One that it cannot is skipped, so that it holds up no other one."""
    if q.get("state") in ("sending", "sent"):           # on their way out (files_out_ui.py): another form, which no peer can bring
        target = q.get("target")
        return type(q["files"]) is list and type(target) is list and bool(target) and type(target[0]) is str
    return sound(q) and ("target" in q or not (q["state"] in ("busy", "partly") or q.get("news")))


def _from(file: dict, sender: str) -> dict:
    """A "saved" that came from a peer keeps the PC that has the file, so that no page names another one."""
    return file | {"saved": {"pc": sender} | file["saved"]} if "saved" in file else file


def from_peer(chat: int, copy, sender: str) -> dict | None:
    """What is kept of a copy from the PC `sender`, which the link has proved (contracts 27.4); None: it is refused, also while this PC is saving
    the files. Of a question that is kept already, only how far it is counts: what a file is, what it is called and where it goes never comes from
    a later copy."""
    if not (sound(copy) and copy["by"] == sender):
        return None
    files = [_from(f, sender) for f in copy["files"]]
    q = chatfiles.kept_files(chat, copy["id"])
    if q is None:
        return copy | {"origin": sender, "files": files}
    me = assist.here().name
    if q.get("by") == me and q.get("state") == "busy":
        return None
    theirs = {f["message"]: f for f in files}
    for f in q["files"]:
        one = theirs.pop(f["message"], None)
        if one and not ("saved" in f and f["saved"].get("pc", me) == me):       # never over what this PC has saved itself
            f.update({part: one[part] for part in ("saved", "why") if part in one})
            if "saved" in f:
                f.pop("why", None)
    if q.get("origin") == sender == q.get("by"):        # files that joined at the PC whose question it is, while that one still has it
        q["files"] += theirs.values()
    return q | {"by": sender, "state": copy["state"]}


def open_one(chat: int) -> dict | None:
    """The question of this bot that he has not answered yet: files that come now join it. Never a copy: the PC that asked would not get them."""
    me = assist.here().name
    found = [q for of, q in chatfiles.questions() if of == chat and q.get("by") == me and q.get("state") in ("new", "asked") and not q.get("old")
             and "origin" not in q and sound(q)]
    return found[-1] if found else None


def moved_back() -> None:
    """This PC has the chat again. A question that sent him to another PC takes no more files: what he has sent there would be saved twice."""
    me = assist.here().name
    for chat, q in chatfiles.questions():
        if q.get("by") == me and q.get("state") == "asked" and q.get("away"):
            with suppress(OSError):
                change(chat, q["id"], old=True)


def change(chat: int, question: str, **fields) -> dict | None:
    """Read and written in one go: files may have joined the question since the caller has looked."""
    q = chatfiles.kept_files(chat, question)
    if q:
        chatfiles.keep_files(chat, q := q | fields)
    return q


def gave(chat: int, question: str, pc: str) -> None:
    """Notes that `pc` gets a copy, before it is sent: whatever happens to the question from here on is told to it. Also noted when the copy
    cannot go: the page then sends him there, so an old question has to say that the files may be on that PC."""
    q = chatfiles.kept_files(chat, question)
    if q and pc not in q.get("given", []):
        change(chat, question, given=[*q.get("given", []), pc])


async def give(pc, chat: int, q: dict) -> bool:
    """The question as it stands to `pc`. One copy after the other: of two on their way at once the older one could arrive last, and stay."""
    async with TURNS.setdefault(pc.name, asyncio.Lock()):
        return await peerway.question(pc, chat, q) is True


def share(chat: int, q: dict) -> None:
    """Tells every PC with a copy, and the one whose copy this is, how the question stands: none of them asks again about what is saved."""
    for name in {*q.get("given", []), q.get("from")} - {None, assist.here().name}:
        if pc := pc_named(name):
            background(give(pc, chat, q))


def waits(panel: Panel, q: dict) -> None:
    """The button on the first page that leads back to the question, for when he goes elsewhere before he answers."""
    if good := [f for f in q["files"] if not files_views.large(f)]:
        panel.waits = [f"{files_views.files(len(good))}: where to?", f"fq:{views.tag(assist.here().name)}:{q['id']}"]


def answered(panel: Panel, question: str) -> None:
    """Takes the button of `question` from the first page. It goes back to an older question of this PC with a file that did not arrive: the newer
    one had taken its place, and nothing else offers that file."""
    if not (panel.waits and panel.waits[1].endswith(question)):
        return
    panel.waits, me = None, assist.here().name
    left = [q for chat, q in chatfiles.questions() if chat == panel.chat and q["id"] != question and sound(q) and q["by"] == me
            and q["state"] == "asked" and not q.get("old") and any(f.get("why") and not f.get("saved") for f in q["files"])]
    if left:
        waits(panel, left[-1])
