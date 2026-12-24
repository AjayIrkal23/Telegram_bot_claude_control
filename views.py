"""Texts and buttons of the pages: pure functions of what a PC answered, so that every page can be drawn without Telegram.

A page is (HTML text, rows of buttons). Its first line names the PC that it is about. A button carries that PC and a mark
of what it means, never a place in a list: it still works after a restart of the bot and on the other listener.
Symbols: ● on, ○ off, ◐ working, ✓ done, ✕ failed, ‹ back, ↻ again. Colours: blue = the next step, green = ready to open,
red = ends something.
"""
from __future__ import annotations

import html
import time

from telegram import CopyTextButton, InlineKeyboardButton as Btn

from agent import mark
from pcs import Offline

LABEL = 34  # a longer button label is cut by the phone anyway


def esc(text) -> str:
    return html.escape(str(text))


def bold(text) -> str:
    return f"<b>{esc(text)}</b>"


def code(text) -> str:
    return f"<code>{esc(text)}</code>"


def quote(text: str, keep: int = 1500) -> str:
    """Machine text that may be long: folded to a few lines until he opens it."""
    return f"<blockquote expandable>{esc(text.strip()[-keep:])}</blockquote>"


def when(ts: float, shown: str, fallback: str) -> str:
    """A time that his app writes its own way ("r": relative, as in "2 hours ago"); older apps show `fallback`."""
    return f'<tg-time unix="{int(ts)}" format="{shown}">{esc(fallback)}</tg-time>'


def clock(ts: float) -> str:
    return time.strftime("%H:%M", time.localtime(ts))


def ago(ts: float) -> str:
    s = max(0, time.time() - ts)
    return next((f"{int(s // d)}{u}" for d, u in ((86400, "d"), (3600, "h"), (60, "m")) if s >= d), "now")


def cut(text: str, size: int = LABEL) -> str:
    return text if len(text) <= size else text[:size - 1].rstrip() + "…"


def tag(pc: str) -> str:
    """A PC in the data of a button: its name, or a mark of it when that would not fit. Never its place in PCS."""
    return pc if len(pc.encode()) <= 12 and ":" not in pc else mark(pc)


def button(text: str, data: str, style: str | None = None) -> Btn:
    return Btn(cut(text), callback_data=data, api_kwargs={"style": style} if style else None)


def link(text: str, url: str, style: str | None = None) -> Btn:
    return Btn(text, url=url, api_kwargs={"style": style} if style else None)


def copy(text: str, value: str) -> Btn:
    return Btn(text, copy_text=CopyTextButton(value), api_kwargs={"style": "primary"})


def title(pc: str, *path: str) -> str:
    """The first line of every page: the PC, then where on it (`path` is HTML)."""
    return " › ".join([bold(pc), *path])


def back(label: str, data: str) -> list[Btn]:
    return [button(f"‹ {label}", data)]


def pager(data, page: int, pages: int) -> list[list[Btn]]:
    """‹ 2 of 3 › with both arrows always in the same place; `data(page)` is what an arrow carries."""
    if pages < 2:
        return []
    return [[button("‹", data((page - 1) % pages)), button(f"{page + 1} of {pages}", "z"), button("›", data((page + 1) % pages))]]


def bar(share: float, width: int = 10) -> str:
    full = round(min(max(share, 0), 1) * width)
    return "█" * full + "░" * (width - full)


def card(pc: str, info: dict) -> str:
    n = info["sessions"]
    lines = [f"● {bold(pc)}", f"{n or 'no'} session{'' if n == 1 else 's'}, {info['free_gb']} GB RAM free, CPU {info['busy']} %"]
    missing = [what for what, gone in (("Claude", not info["logged_in"]), ("GitHub", info["github"] == "")) if gone]
    if missing:
        lines.append(f"○ Not logged in to {' or '.join(missing)}")
    if info["github"] is None:
        lines.append("○ GitHub did not answer")
    return "\n".join(lines)


def home(pcs: list[tuple], note: str = "") -> tuple[str, list]:
    """/start: (name, answer) of every PC, the answer None while it is asked. A PC that does not answer gets no card."""
    online = [(pc, a) for pc, a in pcs if isinstance(a, dict)]
    asked = [pc for pc, a in pcs if a is None]
    broken = [f"✕ {bold(pc)}: {esc(str(a)[-200:])}" for pc, a in pcs if isinstance(a, Exception) and not isinstance(a, Offline)]
    silent = [f"{esc(pc)} does not answer." for pc, a in pcs if isinstance(a, Offline)]
    blocks = [bold("Which PC?" if online or asked else "No PC answers"), *(card(pc, info) for pc, info in online)]
    if asked:
        blocks.append("\n".join(f"◐ asking {esc(pc)}…" for pc in asked))
    elif broken or silent:
        blocks.append("\n".join(broken + silent))
    if note:
        blocks.append(esc(note))
    rows = [[button(pc, f"m:{tag(pc)}", "primary") for pc, _ in online[i:i + 2]] for i in range(0, len(online), 2)]
    if not asked:
        rows.append([button("↻ Check again", "h")])
    return "\n\n".join(blocks), rows


def pc_page(pc: str, info: dict, guard: bool, files: bool = False) -> tuple[str, list]:
    """`guard`: Face Guard runs on this PC; `files`: its app runs, so files can be taken out of it."""
    t, n, total = tag(pc), info["sessions"], info["total_gb"]
    used, no_claude, no_github = total - info["free_gb"], not info["logged_in"], info["github"] == ""
    email, _, plan = info["account"].partition(" (")
    claude = "○ not logged in" if no_claude else code(email) + (f" ({esc(plan)}" if plan else "")
    github = "○ not logged in" if no_github else "did not answer" if info["github"] is None else code(info["github"])
    text = (f"● {bold(pc)}\nClaude: {claude}\nGitHub: {github}\nSessions: {f'{n} running' if n else 'none'}\n"
            f"<pre>RAM  {bar(used / max(total, 1))}  {used} of {total} GB\nCPU  {bar(info['busy'] / 100)}  {info['busy']} %</pre>")
    offers = [[button(label, data, style)] for label, data, style, wanted in (
        ("Log in to Claude", f"al:{t}", "primary", no_claude), ("Log in to GitHub", f"gl:{t}", None, no_github)) if wanted]
    logins = [button(label, data) for label, data, offered in (
        ("Claude login", f"a:{t}", no_claude), ("GitHub", f"g:{t}", no_github)) if not offered]
    more = [*([button("Face Guard", f"gd:{t}")] if guard else []), *([button("Files", f"fl:{t}")] if files else [])]
    rows = [*offers,
            [button("Projects", f"l:{t}:0", None if no_claude else "primary")],
            [button("Sessions", f"ss:{t}:0"), button("Claude at ~", f"p:{t}:~")],
            *([logins] if logins else []),
            *([more] if more else []),
            # The virtual PC (a web_app button), its terminal and quick switches get their rows here.
            [button("‹ PCs", "h"), button("↻ Refresh", f"m:{t}")]]
    return text, rows


def waiting(pc: str, *path: str) -> tuple[str, list]:
    return f"{title(pc, *path)}\n◐ Asking {esc(pc)}…", [back("PCs", "h")]


def offline(pc: str, retry: str) -> tuple[str, list]:
    return (f"{title(pc)}\n✕ Does not answer. It may be switched off or without network.",
            [[button("↻ Try again", retry, "primary")], back("PCs", "h")])


def broke(pc: str, error: str, retry: str) -> tuple[str, list]:
    return f"{title(pc)}\n✕ That did not work.\n{quote(error, 600)}", [[button("↻ Try again", retry)], back(pc, f"m:{tag(pc)}")]


def guard(pc: str, status: str, head: str = "") -> tuple[str, list]:
    """Face Guard of `pc`; its buttons are the ones that the daemon's alerts carry."""
    rows = [[button("Lock", "fg:lock", "primary"), button("Unlock", "fg:unlock")],
            [*back(pc, f"m:{tag(pc)}"), button("↻ Refresh", "fg:status")]]
    return "\n".join(line for line in (title(pc, "Face Guard"), head, status) if line), rows


def guard_down(pc: str, reason: str) -> tuple[str, list]:
    return (f"{title(pc, 'Face Guard')}\n✕ Face Guard does not answer: {esc(reason)}",
            [[button("↻ Try again", f"gd:{tag(pc)}")], back(pc, f"m:{tag(pc)}")])
