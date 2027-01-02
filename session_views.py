"""The pages about Claude sessions: starting one, a running one, its output, the list of them and stopping."""
from __future__ import annotations

import re
from pathlib import Path

from agent import mark
from project_views import middle
from views import LABEL, back, bold, button, clean, clock, code, esc, link, pager, paired, quote, tag, title, when

ROWS = 8
RULES = set("─━│┃┌┐└┘├┤┬┴┼╭╮╰╯═║▔▁▀▄█▌▐- ")  # a terminal line of nothing but these is decoration (or a QR code)


def screen_text(tail: str) -> str:
    """The last lines of a terminal, made readable on a phone: no lines of box characters, no empty prompt, no wide gaps."""
    lines = [re.sub(r" {3,}", "  ", line.rstrip()) for line in clean(tail).splitlines()]
    text = "\n".join(line for line in lines if not set(line) <= RULES and line.strip() not in (">", "❯"))
    # Telegram counts in UTF-16, where an emoji is two: a screen full of them would be refused as too long
    return text.encode("utf-16-le")[-5600:].decode("utf-16-le", "ignore") or "(nothing on its screen)"


def _said(tail: str) -> list[str]:
    return [line.strip() for line in tail.splitlines() if line.strip() and not line.startswith("Pane is dead")]


def reason(tail: str) -> str:
    """The line of a failed start that says why: the last one that speaks of an error, else the last one."""
    lines = _said(tail)
    told = [line for line in lines if re.search(r"(?i)error|fail|denied|not |cannot|unable", line)]
    return (told or lines or ["Claude ended without a word."])[-1][:300]


def starting(pc: str, label: str, doing: str, seconds: int = 0) -> tuple[str, list]:
    took = f" {seconds} s" if seconds else ""
    return f"{title(pc, bold(label))}\n◐ {esc(doing)}…{took}", [back("Projects", f"l:{tag(pc)}:0")]


def session(pc: str, s: dict, state: str = "", back_row: list | None = None, screen: str = "") -> tuple[str, list]:
    """A session that is there: its link, its output, stopping it. `state` is HTML that replaces the line on how it stands,
    `screen` what its terminal showed when a start gave no link."""
    t, key = tag(pc), mark(s["name"])
    if not state:
        since = f" Started {when(s['since'], 'r', 'at ' + clock(s['since']))}." if s.get("since") else ""
        state = "○ Ended. Output shows its last lines." if s["dead"] else f"● Running.{since}"
    lines, rows = [title(pc, bold(s["label"])), state], []
    if s["url"] and not s["dead"]:
        rows.append([link("Open in Claude", s["url"], "success")])
    elif not s["dead"]:
        lines.append(f"In the Claude app, open Code › {esc(s['label'])}.")
    if screen.strip():
        lines.append(quote(screen))
    rows.append([button("Output", f"o:{t}:{key}")])
    rows.append([button("Clear", f"cl:{t}:{key}") if s["dead"] else button("Stop", f"x:{t}:{key}")])
    rows.append([*(back_row or back("Sessions", f"ss:{t}:0")), button("↻ Refresh", f"s:{t}:{key}")])
    return "\n".join(lines), rows


def output(pc: str, s: dict) -> tuple[str, list]:
    t, key = tag(pc), mark(s["name"])
    rows = [[link("Open in Claude", s["url"], "success")]] if s["url"] else []
    rows += paired([*back(middle(s["label"], LABEL - 2), f"s:{t}:{key}"), button("↻ Refresh", f"o:{t}:{key}")])
    return f"{title(pc, bold(s['label']))}\n<pre>{esc(screen_text(s['tail']))}</pre>", rows


def listing(pc: str, found: list[dict], page: int = 0) -> tuple[str, list]:
    t = tag(pc)
    pages = max(1, -(-len(found) // ROWS))
    page %= pages
    rows = [[button(f"{'○' if s['dead'] else '●'} {middle(s.get('label') or Path(s['folder']).name, LABEL - (10 if s['dead'] else 2))}"
                    f"{' (ended)' if s['dead'] else ''}", f"s:{t}:{mark(s['name'])}")] for s in found[page * ROWS:(page + 1) * ROWS]]
    live = sum(not s["dead"] for s in found)
    line = f"{live or 'None'} running. Tap one." if found else "○ No session is running."
    rows = rows + pager(lambda n: f"ss:{t}:{n}", page, pages) if found else [[button("Projects", f"l:{t}:0", "primary")]]
    if live < len(found):
        rows.append([button("Clear ended", f"cl:{t}:all")])
    return f"{title(pc, 'Sessions')}\n{line}", [*rows, *paired([*back(pc, f"m:{t}"), button("↻ Refresh", f"ss:{t}:{page}")])]


def ask_stop(pc: str, s: dict, once: str) -> tuple[str, list]:
    """`once`: the mark of the button that stops (marks.py)."""
    t, key = tag(pc), mark(s["name"])
    return (f"{title(pc, bold(s['label']))}\nStop this session? Its chats end, which can take a minute.",
            [[button("Stop it", f"y:{t}:{key}:{once}", "danger")], [button("Keep it running", f"s:{t}:{key}")]])


def stopping(pc: str, label: str) -> tuple[str, list]:
    return f"{title(pc, bold(label))}\n◐ Stopping… it can take a minute.", [back("Sessions", f"ss:{tag(pc)}:0")]


def stopped(pc: str, label: str) -> tuple[str, list]:
    t = tag(pc)
    return f"{title(pc, bold(label))}\n✓ Stopped.", [[button("Projects", f"l:{t}:0")], back("Sessions", f"ss:{t}:0")]


def failed(pc: str, label: str, why: str, tail: str, retry: str, command: str = "") -> tuple[str, list]:
    more = tail.strip() and _said(tail) != [why]     # one line that is the reason itself is not said twice
    text = f"{title(pc, bold(label))}\n✕ {esc(why[:600])}" + (f"\n{code(command)}" if command else "") + (f"\n{quote(tail)}" if more else "")
    return text, [[button("↻ Try again", retry, "primary")], back("Projects", f"l:{tag(pc)}:0")]


def ready_note(pc: str, label: str, url: str | None) -> tuple[str, tuple]:
    return f"● {bold(label)} is ready on {bold(pc)}.", ([link("Open in Claude", url, "success")],) if url else ()


def failed_note(pc: str, label: str, why: str, command: str = "") -> str:
    return f"✕ {bold(label)} did not start on {bold(pc)}: {esc(why[:200])}" + (f"\n{code(command)}" if command else "")
