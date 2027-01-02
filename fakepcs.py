"""The PCs of one bot without Telegram, for tests (contracts 30.3). No tests in here; no test of the bot writes an Entry or a Pcs of its own."""
from __future__ import annotations

import hashlib

import board
from pcs import Entry, Pcs


def entry(name: str, **over) -> Entry:
    fields = {"id": hashlib.sha256(name.encode()).hexdigest()[:8], "name": name, "host": f"{name}.example.test", "system": "linux",
              "since": 1_700_000_000, "shared": False, "guard": False, "build": "2026-12-24.1", "token": "", "listened": 0, "desktop": True}
    return Entry(**fields | over)


def pcs(*entries: Entry, me: str | None = None, **more) -> Pcs:
    """These PCs as the one named `me` knows them (the first without a name)."""
    mine = next(e for e in entries if me in (None, e.name))
    return Pcs(mine, [e for e in entries if e is not mine], **more)


def one(**more) -> Pcs:
    return pcs(entry("girni", shared=True), **more)


def three(me: str = "girni", **more) -> Pcs:
    """girni (shared, with the app), mercy (his alone, with the app) and studio (the bot alone)."""
    return pcs(entry("girni", shared=True, since=1_700_000_001), entry("mercy", since=1_700_000_002, guard=True),
               entry("studio", host="", since=1_700_000_003), me=me, **more)


def listing(found: Pcs) -> list[dict]:
    """The lines that these PCs have on the board."""
    return [{"command": f"pc_{e.id}", "description": board.describe(e)} for e in found.all]
