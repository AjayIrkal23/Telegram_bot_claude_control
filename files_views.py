"""The pages about files: those that he sends into the chat for a PC, and those that he takes out of a PC. Pure functions, as in views.py.

`app(view)` in here is the address of a page of Docketrun Assist, or None where that does not run.
"""
from __future__ import annotations

import re

from telegram import InlineKeyboardButton as Btn, WebAppInfo

from chatfiles import FIRST, called
from views import back, bold, button, clock, code, cut, esc, pager, tag, title
from vpc.common.files.telegram import IN

SHORT = 18     # two buttons with labels up to this length fit side by side on a phone
FOLDERS = 8    # folders that he has allowed, on one question
KEEPS = "Telegram keeps a copy of what goes through the chat."
WAY = "Another folder: open it in the app, tap ⋯, then “Allow the chat to save here”."


def size(count: int) -> str:
    for unit, step in (("GB", 10**9), ("MB", 10**6), ("KB", 1000)):
        if count >= step:
            shown = f"{count / step:.1f}" if count / step < 9.95 else f"{count / step:.0f}"
            return f"{shown.removesuffix('.0')} {unit}"
    return f"{count} bytes"


def files(count: int) -> str:
    return f"{count} file{'' if count == 1 else 's'}"


def names(listed: list[str], most: int = 3) -> str:
    """HTML: "a, b, c and 4 more"."""
    more = len(listed) - most
    return ", ".join(esc(cut(name, 40)) for name in listed[:most]) + (f" and {more} more" if more > 0 else "")


def place(folder: str) -> str:
    """A folder as he knows it: without the home folder in front."""
    return re.sub(r"^(/home/[^/]+|/root)/", "", folder)


def in_app(label: str, address: str | None, style: str | None = None) -> list[list[Btn]]:
    """A row with a button that opens the app; no row without an app."""
    return [[Btn(label, web_app=WebAppInfo(address), api_kwargs={"style": style} if style else None)]] if address else []


def paired(buttons: list[Btn]) -> list[list[Btn]]:
    """Two in a row where both labels are short."""
    rows: list[list[Btn]] = []
    for one in buttons:
        if rows and len(rows[-1]) == 1 and len(rows[-1][0].text) <= SHORT >= len(one.text):
            rows[-1].append(one)
        else:
            rows.append([one])
    return rows


def large(file: dict) -> bool:
    return (file.get("size") or 0) > IN


def _too_large(listed: list[dict]) -> str:
    if len(listed) == 1:
        return f"✕ {esc(cut(called(listed[0]), 40))} is {size(listed[0]['size'])}; the chat takes 20 MB."
    return f"✕ Too large, the chat takes 20 MB a file: {names([called(f) for f in listed])}."


# files that he has sent

def question(here: str, q: dict, offers: list[tuple[str, list[dict]]], asked: list[str], app, tell: bool) -> tuple[str, list]:
    """Where to? `offers`: the PCs that have answered, with their folders; `asked`: those that have not yet; `tell`: his first question, which
    also says what need not be said again."""
    good, big = [f for f in q["files"] if not large(f)], [f for f in q["files"] if large(f)]
    end = [button("Cancel", f"fx:{tag(here)}:{q['id']}"), button("↻ Refresh", f"fq:{tag(here)}:{q['id']}")]
    if not good:
        return _too_large(big), [*in_app("Send it with the app", app("share"), "primary"), back("PCs", "h")]
    head = cut(called(good[0]), 40) if len(good) == 1 else files(len(good))
    total = sum(f.get("size") or 0 for f in good)
    lines = [bold(head) + (f" · {size(total)}" if total else ""), "Where to?" if offers or asked else "✕ No PC answers now. The files stay here."]
    lines += [f"{'It goes' if len(good) == 1 else 'They go'} to the folder From Telegram."] if offers else []
    more = [_too_large(big)] if big else []
    more += [f"◐ asking {esc(pc)}…" for pc in asked]
    more += [WAY] if tell and offers and app("files") else []
    more += [KEEPS] if tell else []

    def target(label: str, pc: str, key: str, style: str | None = None) -> Btn:
        return button(label, f"ft:{tag(pc)}:{q['id']}:{key}", style)
    first = [target(f"Save on {pc}", pc, FIRST, "primary") for pc, _ in offers]
    allowed = [target(f"{pc} · {one['label']}", pc, one["key"]) for pc, folders in offers for one in folders if one["key"] != FIRST][:FOLDERS]
    rows = [*paired(first), *paired(allowed), *(in_app("Another folder…", app("files")) if offers else []),
            *(in_app("Send it with the app", app("share")) if big else []), end]
    return "\n\n".join(["\n".join(lines), *more]), rows


def progress(pc: str, number: int, total: int, file: dict) -> tuple[str, list]:
    return f"{title(pc, 'Files')}\n◐ {number} of {total} … {esc(cut(called(file), 40))}", [back("PCs", "h")]


def result(pc: str, q: dict, app) -> tuple[str, list]:
    saved = [f for f in q["files"] if f.get("saved")]
    failed = [f for f in q["files"] if not f.get("saved") and not large(f)]
    big = [f for f in q["files"] if large(f)]
    lines = []
    if saved:
        what = "file is" if len(saved) == 1 else "files are"
        lines.append(f"✓ {len(saved)} {what} on {esc(pc)} in {code(place(saved[-1]['saved']['folder']))}.")
        other = [f["saved"]["name"] for f in saved if f.get("name") and f["saved"]["name"] != f["name"]]
        if other:
            lines.append(f"The name was there already, so {'it is' if len(other) == 1 else 'they are'} called {names(other)}.")
    reasons = list(dict.fromkeys(f["why"] for f in failed))
    for why in reasons[:5]:                             # a message has 4,096 characters
        lines.append(f"✕ {names([called(f) for f in failed if f['why'] == why])}: {esc(cut(why, 300))}")
    if reasons[5:]:
        lines.append(f"✕ {files(sum(f['why'] in reasons[5:] for f in failed))} more did not arrive.")
    if big:
        lines.append(_too_large(big))
    here = f"{tag(pc)}:{q['id']}"
    rows = []
    if failed:
        rows += [[button("Try again", f"ft:{here}:{q['target'][1]}", "primary")], [button("Somewhere else", f"fq:{here}")]]
    rows += in_app("Send it with the app", app("share")) if failed or big else []
    rows += in_app("Show in the app", app("transfers")) if saved else []
    return "\n".join([title(pc, "Files"), *lines]), [*rows, back(pc, f"m:{tag(pc)}")]


def cancelled() -> tuple[str, list]:
    return "○ Not saved. The files stay in the chat.", [back("PCs", "h")]


def over() -> tuple[str, list]:
    return "○ These files have been dealt with already.", [back("PCs", "h")]


# files of a PC, for the chat

def closed(pc: str, address: str | None) -> tuple[str, list]:
    text = (f"{title(pc, 'Files')}\n○ Not open.\n\nTaking files out of {esc(pc)} through the chat needs your yes in the app, for a short time. "
            "Whoever has your Telegram open cannot do it alone.")
    return text, [*in_app("Allow in the app", address, "primary"), [*back(pc, f"m:{tag(pc)}"), button("↻ Refresh", f"fl:{tag(pc)}")]]


def folder(pc: str, view: dict, tell: bool) -> tuple[str, list]:
    """A page of a folder, or of the places when it has no id."""
    t, at = tag(pc), view["id"]
    lines = [title(pc, "Files", *([esc(cut(view["label"], 40))] if at else [])),
             f"● Open until {clock(view['until'])}"]
    if not view["rows"]:
        lines.append("Nothing to show in here.")
    if tell:
        lines.append(f"\n{KEEPS}")
    rows = []
    for one in view["rows"]:
        if one["type"] == "dir":
            rows.append([button(f"{cut(one['name'], 30)} ›", f"fo:{t}:{one['id']}:0")])
        else:
            rows.append([button(f"{'✓ ' if one['marked'] else ''}{cut(one['name'], 21)} · {size(one['size'])}", f"fm:{t}:{one['id']}")])
    rows += pager(lambda page: f"fo:{t}:{at}:{page}", view["page"], view["pages"])
    marked = view["marked"]
    if marked["n"]:
        rows.append([button(f"Send {files(marked['n'])} ({size(marked['bytes'])})", f"fs:{t}", "primary")])
    rows.append([*([button("Up", f"fo:{t}:{view['up']}:0" if view["up"] else f"fl:{t}")] if at else []),
                 *([button("Unmark all", f"fc:{t}:{at or '-'}:{view['page']}")] if marked["n"] else [])])
    return "\n".join(lines), [*filter(None, rows),
                              [*back(pc, f"m:{t}"), button("↻ Refresh", f"fo:{t}:{at}:{view['page']}" if at else f"fl:{t}")]]


def sending(pc: str) -> tuple[str, list]:
    return f"{title(pc, 'Files')}\n◐ Sending…", [back(pc, f"m:{tag(pc)}")]


def sent(pc: str, got: dict, address: str | None) -> tuple[str, list]:
    lines = [title(pc, "Files")]
    if got["sent"]:
        lines.append(f"✓ {files(got['sent'])} sent.")
    if got["too_large"]:
        lines.append(f"✕ Too large, the chat takes 50 MB a file: {names(got['too_large'])}.")
    if got["failed"]:
        lines.append(f"✕ Not sent: {names(got['failed'])}." + (f" {esc(got['why'])}" if got.get("why") else ""))
    rows = [[button("Try again", f"fs:{tag(pc)}", "primary")]] if got["failed"] and got["until"] else []
    rows += in_app("Get it with the app", address) if got["too_large"] or got["failed"] else []
    return "\n".join(lines), [*rows, [button("Files", f"fl:{tag(pc)}")], back(pc, f"m:{tag(pc)}")]


def lost(pc: str) -> tuple[str, list]:
    return (f"{title(pc, 'Files')}\n✕ {esc(pc)} does not answer any more. What was on its way may still arrive.",
            [[button("↻ Look again", f"fl:{tag(pc)}", "primary")], back("PCs", "h")])
