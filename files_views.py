"""The pages about files: those that he sends into the chat for a PC, and those that he takes out of a PC. Pure functions, as in views.py.

`app(view)` in here is the address of a page of Docketrun Assist, or None where that does not run.
"""
from __future__ import annotations

import re

from telegram import InlineKeyboardButton as Btn, WebAppInfo

from chatfiles import FIRST, called
from views import back, bold, button, clock, code, cut, esc, pager, paired, tag, title
from vpc.common.files.telegram import IN, OUT

FOLDERS = 8    # folders that he has allowed, on one question
KEEPS = "Telegram keeps a copy of what goes through the chat."
WAY = "Another folder: open it in the app, tap ⋯, then “Allow the chat to save here”."


def size(count: int) -> str:
    for unit, step in (("GB", 10**9), ("MB", 10**6), ("KB", 1000)):
        if count >= step * 0.9995:                      # what would round up to "1000 KB" is "1 MB"
            shown = f"{count / step:.1f}" if count / step < 9.95 else f"{count / step:.0f}"
            return f"{shown.removesuffix('.0')} {unit}"
    return f"{count} byte{'' if count == 1 else 's'}"


def files(count: int) -> str:
    return f"{count} file{'' if count == 1 else 's'}"


def names(listed: list[str], most: int = 3) -> str:
    """HTML: "a, b, c and 4 more"."""
    more = len(listed) - most
    return ", ".join(esc(cut(name, 40)) for name in listed[:most]) + (f" and {more} more" if more > 0 else "")


def place(folder: str) -> str:
    """A folder as he knows it: without the home folder in front, and of a very long path the end."""
    known = re.sub(r"^(/home/[^/]+|/root)/", "", folder)
    return known if len(known) <= 200 else f"…{known[-199:]}"


def in_app(label: str, address: str | None, style: str | None = None) -> list[list[Btn]]:
    """A row with a button that opens the app; no row without an app."""
    return [[Btn(label, web_app=WebAppInfo(address), api_kwargs={"style": style} if style else None)]] if address else []


def large(file: dict) -> bool:
    return (file.get("size") or 0) > IN


def _too_large(listed: list[dict]) -> str:
    if len(listed) == 1:
        return f"✕ {esc(cut(called(listed[0]), 40))} is {size(listed[0]['size'])}; the chat takes 20 MB."
    return f"✕ Too large, the chat takes 20 MB a file: {names([called(f) for f in listed])}."


# files that he has sent

def question(here: str, q: dict, offers: list[tuple[str, list[dict]]], asked: list[str], app, tell: bool,
             away: list[str] = ()) -> tuple[str, list]:
    """Where to? `offers`: the PCs that have answered, with their folders; `asked`: those that have not yet; `away`: those without a
    link, which he has to go to; `tell`: his first question, which also says what need not be said again."""
    good, big = [f for f in q["files"] if not large(f)], [f for f in q["files"] if large(f)]
    end = [button("Cancel", f"fx:{tag(here)}:{q['id']}"), button("↻ Refresh", f"fq:{tag(here)}:{q['id']}")]
    if not good:
        return _too_large(big), [*in_app("Send it with the app", app("files"), "primary"), back("PCs", "h")]
    head = cut(called(good[0]), 40) if len(good) == 1 else files(len(good))
    total = sum(f.get("size") or 0 for f in good)
    lines = [bold(head) + (f" · {size(total)}" if total else ""), "Where to?" if offers or asked else
             f"✕ No PC answers now. {'It stays' if len(good) == 1 else 'They stay'} here."]
    lines += [f"{'It goes' if len(good) == 1 else 'They go'} to the folder From Telegram."] if offers else []
    more = [_too_large(big)] if big else []
    got = [pc for pc in q.get("given", []) if pc != here] if q.get("old") else []   # one of them may have saved them without this PC hearing of it
    more += [f"{'It' if len(good) == 1 else 'They'} may be on {' or '.join(map(esc, got))} already."] if got else []
    more += [f"◐ asking {esc(pc)}…" for pc in asked]
    if away:
        whom, where = (esc(away[0]), f"to {esc(away[0])}") if len(away) == 1 else ("another PC", "there")
        them, files_ = ("it", "the file") if len(good) == 1 else ("them", "the files")
        more.append(f"To save {them} on {whom}: go {where} and send {files_} again.")
    more += [WAY] if tell and offers and app("files") else []
    more += [KEEPS] if tell else []

    def target(label: str, pc: str, key: str, style: str | None = None) -> Btn:
        return button(label, f"ft:{tag(pc)}:{q['id']}:{key}", style)
    first = [target(f"Save on {pc}", pc, FIRST, "primary") for pc, _ in offers]
    theirs = [(pc, [one for one in folders if one["key"] != FIRST]) for pc, folders in offers]
    share = FOLDERS // max(sum(bool(folders) for _, folders in theirs), 1)     # the many folders of one PC must not push out the other's
    allowed = [target(f"{pc} · {one['label']}", pc, one["key"]) for pc, folders in theirs for one in folders[:share]]
    more += [f"{esc(pc)} allows {len(folders)} folders. Here are {share}, the last used first." for pc, folders in theirs if len(folders) > share]
    rows = [*paired(first), *paired(allowed), *(in_app("Another folder…", app("files")) if offers else []),
            *(in_app("Send it with the app", app("files")) if big else []), *paired([button(f"Go to {pc}", f"m:{tag(pc)}") for pc in away]),
            end]
    return "\n\n".join(["\n".join(lines), *more]), rows


def progress(pc: str, number: int, total: int, file: dict) -> tuple[str, list]:
    return f"{title(pc, 'Files')}\n◐ {number} of {total} … {esc(cut(called(file), 40))}", [back("PCs", "h")]


def result(pc: str, q: dict, app, elsewhere: bool = True) -> tuple[str, list]:
    saved = [f for f in q["files"] if f.get("saved")]
    failed = [f for f in q["files"] if not f.get("saved") and not large(f)]
    big = [f for f in q["files"] if large(f)]
    lines, on = [], {}
    for f in saved:                                     # a peer told of those that name their PC
        on.setdefault(f["saved"].get("pc", pc), []).append(f)
    for where, there in sorted(on.items(), key=lambda one: one[0] != pc):
        if where == pc:
            what = "file is" if len(there) == 1 else "files are"
            lines.append(f"✓ {len(there)} {what} on {esc(pc)} in {code(place(there[-1]['saved']['folder']))}.")
        else:
            lines.append(f"✓ {names([called(f) for f in there])} {'is' if len(there) == 1 else 'are'} on {esc(where)}.")
        other = [f["saved"]["name"] for f in there if f.get("name") and f["saved"]["name"] != f["name"]]
        if other:                                       # under the line of the PC that gave it the other name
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
        rows += [[button("↻ Try again", f"ft:{here}:{q['target'][1]}", "primary")]]
        rows += [[button("Somewhere else", f"fq:{here}")]] if elsewhere else []
    rows += in_app("Send it with the app", app("files")) if failed or big else []
    rows += in_app("Show in the app", app("transfers")) if pc in on else []
    return "\n".join([title(pc, "Files"), *lines]), [*rows, back(pc, f"m:{tag(pc)}")]


def cancelled(rest: int = 0, asked: int = 0) -> tuple[str, list]:
    """`rest`: how many are not saved, when others of the same question are. `asked`: how many the question had."""
    text = f"Not saved. {'The file stays' if asked == 1 else 'The files stay'} in the chat."
    if rest:
        text = f"{files(rest)} not saved. {'It stays' if rest == 1 else 'They stay'} in the chat."
    return f"○ {text}", [back("PCs", "h")]


def over(known: bool = True) -> tuple[str, list]:
    text = "These files have been dealt with already." if known else "These files are not known here. Send them again."
    return f"○ {text}", [back("PCs", "h")]


def elsewhere(pc: str) -> tuple[str, list]:
    """A button of this PC for files that another one has taken meanwhile."""
    return f"○ These files are being saved on {esc(pc)}. If they are missing, send them again.", [back("PCs", "h")]


# files of a PC, for the chat

def closed(pc: str, address: str | None) -> tuple[str, list]:
    text = (f"{title(pc, 'Files')}\n○ Not open.\n\nTaking files out of {esc(pc)} through the chat needs your yes in the app, for a short time. "
            "Whoever has your Telegram open cannot do it alone.")
    return text, [*in_app("Allow in the app", address, "primary"), *paired([*back(pc, f"m:{tag(pc)}"), button("↻ Refresh", f"fl:{tag(pc)}")])]


def folder(pc: str, view: dict, tell: bool) -> tuple[str, list]:
    """A page of a folder, or of the places when it has no id."""
    t, at = tag(pc), view["id"]
    lines = [title(pc, "Files", *([esc(cut(view["label"], 40))] if at else [])),
             f"● Open until {clock(view['until'])}"]
    if not view["rows"]:
        lines.append("○ Nothing to show in here.")
    if any(one["type"] != "dir" and one["size"] > OUT for one in view["rows"]):
        lines.append("The chat takes at most 50 MB a file. Larger ones go with the app.")
    if tell:
        lines.append(f"\n{KEEPS}")
    rows = []
    for one in view["rows"]:
        if one["type"] == "dir":
            rows.append([button(f"{cut(one['name'], 30)} ›", f"fo:{t}:{one['id']}:0")])
        else:
            rows.append([button(f"{'✓ ' if one['marked'] else ''}{cut(one['name'], 20)} · {size(one['size'])}", f"fm:{t}:{one['id']}")])
    rows += pager(lambda page: f"fo:{t}:{at or '-'}:{page}", view["page"], view["pages"])
    marked = view["marked"]
    if marked["n"]:
        rows.append([button(f"Send {files(marked['n'])} ({size(marked['bytes'])})", f"fs:{t}", "primary")])
    rows.append([*([button("Up", f"fo:{t}:{view['up']}:0" if view["up"] else f"fl:{t}")] if at else []),
                 *([button("Unmark all", f"fc:{t}:{at or '-'}:{view['page']}")] if marked["n"] else [])])
    return "\n".join(lines), [*filter(None, rows),
                              *paired([*back(pc, f"m:{t}"), button("↻ Refresh", f"fo:{t}:{at}:{view['page']}" if at else f"fl:{t}")])]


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
    rows = [[button("↻ Try again", f"fs:{tag(pc)}", "primary")]] if got["failed"] and got["until"] else []
    rows += in_app("Get it with the app", address) if got["too_large"] or got["failed"] else []
    return "\n".join(lines), [*rows, [button("Files", f"fl:{tag(pc)}")], back(pc, f"m:{tag(pc)}")]


def lost(pc: str, what: str = "") -> tuple[str, list]:
    return (f"{title(pc, 'Files')}\n✕ {what or f'{esc(pc)} does not answer any more.'} What was on its way may still arrive.",
            [[button("↻ Look again", f"fl:{tag(pc)}", "primary")], back("PCs", "h")])
