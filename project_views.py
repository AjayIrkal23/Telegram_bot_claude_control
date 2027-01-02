"""The pages about the folders of a PC: the list, a search in it, one folder, and its past chats."""
from __future__ import annotations

import re

from agent import mark
from views import LABEL, ago, back, bold, button, clean, code, cut, esc, pager, tag, title

PAGE_ROWS, CHAT_ROWS = 8, 8
SHORT = 15  # two names of at most this length share a row


def middle(name: str, size: int = LABEL) -> str:
    """A long name of a folder loses its middle: folders that differ at their end stay apart on the buttons."""
    name = clean(name)
    head = (size - 1) // 3
    return name if len(name) <= size else f"{name[:head]}…{name[-(size - 1 - head):]}"


def no_code(pc: str) -> tuple[str, list]:
    t = tag(pc)
    return f"{title(pc, 'Projects')}\n○ No login is waiting for a code here.", [[button("All projects", f"l:{t}:0")], back(pc, f"m:{t}")]


def rows_of(names: list[str]) -> list[list[str]]:
    """Short names two to a row, long ones alone, in the order of the list."""
    rows: list[list[str]] = []
    for name in names:
        if rows and len(rows[-1]) == 1 and len(rows[-1][0]) <= SHORT and len(name) <= SHORT:
            rows[-1].append(name)
        else:
            rows.append([name])
    return rows


def search_data(pc_tag: str, page: int, query: str) -> str:
    """A search in the 64 bytes of a button: a very long query is cut, which only finds more."""
    room = 64 - len(f"f:{pc_tag}:999:".encode())
    return f"f:{pc_tag}:{page}:{query.encode()[:room].decode(errors='ignore')}"


def projects(pc: str, listing: dict, page: int = 0, query: str = "") -> tuple[str, list]:
    t, names = tag(pc), listing["names"]
    found = [name for name in names if query.lower() in name.lower()]
    rows = rows_of(found)
    pages = max(1, -(-len(rows) // PAGE_ROWS))
    page %= pages
    if query:
        head = title(pc, f"“{esc(cut(query))}”")
        line = f"{len(found)} of {len(names)} folders match." if found else "○ No folder matches. Try another name."
    else:
        head = title(pc, "Projects")
        root = re.sub(r"/home/[^/ ]+", "~", listing["root"])  # short enough to stay on a line or two
        line = f"{len(names)} folders. Type a name to search." if names else f"○ No folders yet in {code(root)}"
    keys = [[button(middle(name), f"p:{t}:{mark(name)}") for name in row] for row in rows[page * PAGE_ROWS:(page + 1) * PAGE_ROWS]]
    keys += pager(lambda n: search_data(t, n, query) if query else f"l:{t}:{n}", page, pages)
    if query:
        keys.append([button("All projects", f"l:{t}:0")])
    return f"{head}\n{line}", [*keys, back(pc, f"m:{t}")]


def project(pc: str, label: str, key: str) -> tuple[str, list]:
    """A folder without a session: start one, or pick up a past chat."""
    t = tag(pc)
    return (f"{title(pc, bold(label))}\n○ No session running.",
            [[button("New session", f"n:{t}:{key}", "primary")], [button("Resume a chat", f"r:{t}:{key}:0")],
             back(pc, f"m:{t}") if key == "~" else back("Projects", f"l:{t}:0")])


def chats(pc: str, label: str, key: str, found: list[dict], page: int = 0) -> tuple[str, list]:
    t, head = tag(pc), title(pc, bold(label))
    if not found:
        return f"{head}\n○ No past chats here yet.", [[button("New session", f"n:{t}:{key}", "primary")], back(middle(label, LABEL - 2), f"p:{t}:{key}")]
    pages = -(-len(found) // CHAT_ROWS)
    page %= pages
    rows = []
    for c in found[page * CHAT_ROWS:(page + 1) * CHAT_ROWS]:
        age = f" ({ago(c['mtime'])})"               # the title gives way to it: a chat of last year has one digit more
        rows.append([button(cut(c["title"], LABEL - len(age)) + age, f"c:{t}:{key}:{mark(c['id'])}")])
    rows += pager(lambda n: f"r:{t}:{key}:{n}", page, pages)
    return f"{head}\nResume which chat? Newest first.", [*rows, back(middle(label, LABEL - 2), f"p:{t}:{key}")]
