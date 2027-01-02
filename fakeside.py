"""The PCs behind the fake chat (`fakechat.py`): what they answer from a table, and what stands in for the list of the PCs and the peer
link. No tests in here."""
from __future__ import annotations

import asyncio
from dataclasses import replace

import agent
import fakepcs
import peerway
from agent import mark
from pcs import PCS, Offline

INFO = {"account": "me@example.com (Max)", "logged_in": True, "github": "octo", "sessions": 2, "free_gb": 19, "total_gb": 31, "busy": 12,
        "disk_pct": 61, "since": 1760000000, "vpc": None}
FRESH = {**INFO, "account": "nobody (logged out)", "logged_in": False, "github": "", "sessions": 0}
SESSION = {"name": "rc-api", "folder": "/r/api", "label": "api", "dead": False, "since": 1760000000, "url": "https://claude.ai/code/session_A",
           "tail": "> hello\n────────────\n⏺ Done.      right\n"}
OPENED = {"session": "rc-api", "url": "https://claude.ai/code/session_A", "state": "running", "reused": False, "tail": ""}
CHATS = [{"id": f"id{i}", "title": f"chat {i}", "mtime": 0} for i in range(10)]


def folder(label: str, live: dict | None = None) -> dict:
    return {"path": f"/r/{label}", "label": label, "session": live}


def fill(pc, names=("api", "web"), **more) -> None:
    """The answers of a PC with these projects."""
    pc.answers |= {"projects": {"root": "/r", "names": list(names)}, "chats": lambda path: CHATS, "open_chat": OPENED,
                   "find": lambda key: next((folder(n) for n in names if mark(n) == key),
                                            folder("Home folder") if key == "~" else None), **more}


class FakePc:
    """A PC that answers from a table; an operation that is not in it means that the PC is offline, or has no app. An answer may be
    a function of the arguments, or a coroutine function that takes its time. `here`: the bot runs on it; `linked`: the peer link
    reaches it while the bot runs elsewhere."""

    def __init__(self, index: int, name: str, here: bool, **answers):
        self.index, self.name, self.answers, self.calls = index, name, answers, []
        self.starts_here, self.linked, self.told = here, True, []

    @property
    def here(self) -> bool:
        return PCS.me.name == self.name

    @here.setter
    def here(self, runs: bool) -> None:
        if runs:
            PCS.me = PCS.named(self.name)

    async def call(self, op, wait=20, **args):
        self.calls.append((op, args))
        if op not in self.answers:
            if op == "app_page":
                return None
            raise Offline(self.name)
        answer = self.answers[op]
        if callable(answer):
            answer = answer(**args)
        if asyncio.iscoroutine(answer):
            answer = await answer
        if isinstance(answer, Exception):
            raise answer
        return answer

    def did(self, op: str) -> list[dict]:
        return [args for name, args in self.calls if name == op]


def known_as(name: str, /, **change) -> None:
    """Changes what the list of the PCs says of `name`."""
    old = PCS.named(name)
    new = replace(old, **change)
    PCS.all = [new if e is old else e for e in PCS.all]
    PCS.me = new if PCS.me is old else PCS.me


class _Asked(dict):
    """agent.OPS of the PC that the bot runs on."""

    def __init__(self, found):
        super().__init__()
        self.found = found

    def __getitem__(self, op):
        async def ask(**args):
            return await next(pc for pc in self.found if pc.name == PCS.me.name).call(op, **args)
        return ask


def _link(found) -> dict:
    """peerway.py: what the agent of the bot's PC would be told by the others. A PC with nothing in its table is off."""
    async def answer(name: str, op: str, **args):
        pc = next((p for p in found if p.name == name and p.name != PCS.me.name and p.linked and p.answers), None)
        if pc is None or (op not in pc.answers and op != "app_page"):
            return None
        try:
            return await pc.call(op, **args)
        except (Offline, RuntimeError):
            return None

    async def rows():
        return [{"name": p.name, "host": getattr(PCS.named(p.name), "host", ""), "online": bool(p.answers), "bot_id": None}
                for p in found if p.linked and p.name != PCS.me.name]

    async def app(cmd, args=None):      # what `peerway` asks the agent itself: it is there
        return {"rows": await rows()}

    async def home():
        return None

    async def card(entry):
        return await answer(entry.name, "info")

    async def page(entry):
        return await answer(entry.name, "app_page")

    async def targets(entry):
        return await answer(entry.name, "targets")

    async def question(entry, chat, q):
        return True if await answer(entry.name, "keep_files", chat=chat, question=q) is not False else None

    async def lock_all(entry):
        done = await answer(entry.name, "vpc", cmd="lock_all", args={})
        return None if done is None else {"locked": [entry.name], "missed": []}

    async def tell(entry, update_id, panel):
        pc = next((p for p in found if p.name == entry.name and p.linked and p.answers), None)
        if pc is None:
            return None
        pc.told.append((update_id, panel))
        return True

    async def nothing(*args):
        return None

    async def claims():
        return []

    return {"_ask": app, "rows": rows, "home": home, "card": card, "page": page, "targets": targets, "question": question, "lock_all": lock_all,
            "tell": tell, "bye": nothing, "state": nothing, "claims": claims, "forget": nothing}


def stand(monkeypatch, *found) -> None:
    """The list of the PCs is these, in this order, and the bot runs on the one that says so. What it asks of that one comes from its
    table; of another one it hears only what the peer link tells."""
    entries = [fakepcs.entry(pc.name, host="", since=1_700_000_000 + i, shared=i > 0, guard=i == 0) for i, pc in enumerate(found)]
    monkeypatch.setattr(PCS, "all", entries)
    monkeypatch.setattr(PCS, "me", next(e for e, pc in zip(entries, found) if pc.starts_here))
    monkeypatch.setattr(PCS, "names", "")
    monkeypatch.setattr(PCS, "_notes", {})
    monkeypatch.setattr(PCS, "book", None)
    monkeypatch.setattr(agent, "OPS", _Asked(found))
    for name, stand_in in _link(found).items():
        monkeypatch.setattr(peerway, name, stand_in)
