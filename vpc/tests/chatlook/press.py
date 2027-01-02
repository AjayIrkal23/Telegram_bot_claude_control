"""The run over the whole chat: every scenario is walked, every page drawn, and qa/out/chat written in the form of contracts 30.6.
What the list holds and no walk reached is missing: the run then ends with 1 (test_chatlook.py)."""
from __future__ import annotations

import json
import re
import subprocess
from pathlib import Path

import bot
import menu
import session_ui
import vpc_calls
import vpc_menu
import vpc_ui
from draw import note_html, page_html, read, shoot
from drawn import Lines
from expects import expected
from marks import MARKS
from notes import said
from places import BOT, listed
from views import SHORT
from walk import COMMANDS, TOGETHER, Seen, Walk
from world import FIFTY, LONG, NAMES, SCENARIOS, USUAL, scenario

WEB = BOT / "vpc/web"
OUT = WEB / "qa/out/chat"
NAMED = sorted({*NAMES, *LONG, *USUAL, *FIFTY, "Home folder"}, key=len, reverse=True)


def forget() -> None:
    """What the bot keeps in memory, so that one scenario does not stand on another's taps."""
    for kept in (session_ui.OPENING, session_ui.STARTING, session_ui.STOPPING, vpc_ui.TESTING, vpc_calls.CHANGING, vpc_menu.SHOWN, menu.TAKEN, MARKS.kept):
        kept.clear()


async def walk_all(monkeypatch, names=tuple(SCENARIOS)) -> Seen:
    seen = Seen()
    seen.watch(monkeypatch)
    seen.lines = Lines()
    seen.lines.watch(monkeypatch)
    for name in [*names, "notices"]:
        with monkeypatch.context() as one:
            forget()
            walk = Walk(seen, name, scenario(one, "two PCs" if name == "notices" else name), SCENARIOS.get(name, {}).get("broken", False))
            await (walk.notices() if name == "notices" else walk.run())
    passing = passed(seen)
    for i in range(0, len(passing), TOGETHER):
        seen.pages[("passing", i)] = {"scenario": "while it works", "messages": passing[i:i + TOGETHER], "popup": ""}
    return seen


def passed(seen: Seen) -> list[dict]:
    """The messages that stood only while something was asked or done: the walk looks when it is over, he looks at these for seconds."""
    def alone(message: dict) -> tuple:
        return shape({"messages": [message], "popup": ""})

    stood = {alone(message) for page in seen.pages.values() for message in page["messages"]}
    return list({key: message for message in seen.drawn.values() if (key := alone(message)) not in stood}.values())


def missing(found: list[dict], seen: Seen, exempt: dict) -> list[str]:
    reached = seen.made | {f"route:{kind}" for kind in seen.kinds} | seen.commands | seen.notices
    return [item["place"] for item in found if item["place"] not in reached and item["place"] not in exempt]


def shape(page: dict) -> tuple:
    """Pages that a looker sees as one: names, figures and which rows of a list are ticked aside. A long name stays long."""
    def bare(text: str) -> str:
        for name in NAMED:
            text = text.replace(name, "L" if len(name) > SHORT else "N")
        return re.sub(r"\d+", "0", text)

    def row(buttons: list) -> tuple:
        return tuple(((b["data"] or "").split(":")[0], b["style"], bare(b["text"])) for b in buttons)

    return bare(page["popup"]), tuple(page.get("popups", ())), tuple((bare(m["text"]), tuple(dict.fromkeys(row(one) for one in m["rows"]))) for m in page["messages"])


def grouped(seen: Seen) -> tuple[list[list[dict]], dict]:
    """The pages by their shape, the first of each to be drawn, and where each page of the walk is drawn."""
    groups: dict[tuple, list] = {}
    index = {}
    for key, page in seen.pages.items():
        found = groups.setdefault(shape(page), [])
        found.append(page)
        index[key] = list(groups).index(shape(page))
    return list(groups.values()), index


PLANTED = 20    # pictures with a fault of their own among the real ones: two for each pack of thirty sheets


def pictures(seen: Seen, groups: list, out: Path) -> tuple[list[dict], list[str]]:
    """Draws one page of each shape and every notification; returns the list for the sheets and what is cut."""
    pushes = [note for note in said("girni") if note["push"]]
    copied = sorted({int((i + 0.5) * len(groups) / PLANTED) for i in range(PLANTED)} if groups else [])
    names = [f"page-{i}" for i in range(len(groups))] + [f"note-{i}" for i in range(len(pushes))] + [f"other-{i}" for i in range(len(copied))]
    documents = [page_html(group[0]) for group in groups] + [note_html(note["push"], "girni") for note in pushes] + [page_html(groups[i][0]) for i in copied]
    first = len(groups) + len(pushes)
    drawn = shoot(documents, out / "pictures", names, {first + n: n for n in range(len(copied))})
    entries = []
    for name, group in zip(names, groups):
        page = group[0]
        text = "\n".join([read(m["text"]) + " " + " ".join(b["text"] for row in m["rows"] for b in row) for m in page["messages"]] + page.get("popups", []))
        datas = [b["data"] for one in group for m in one["messages"] for row in m["rows"] for b in row if b["data"]]
        covers = sorted({seen.by_data[data] for data in datas if data in seen.by_data}) + sorted({f"route:{data.split(':')[0]}" for data in datas})
        entries.append({"file": f"pictures/{name}.png", "place": covers[0] if covers else "page", "covers": covers, "text": text + " " + page["popup"],
                        "what": f"{page['scenario']}: {text.splitlines()[0][:60] if text else ''}"})
    for name, note in zip(names[len(groups):first], pushes):
        entries.append({"file": f"pictures/{name}.png", "place": f"notice:{note['name']}", "covers": [f"notice:{note['name']}"],
                        "text": f"girni {note['push']['text']}", "what": f"notification {note['push']['kind']}"})
    entries += [entries[i] | {"file": f"pictures/{name}.png", "covers": [], "planted": found["planted"]}
                for i, name, found in zip(copied, names[first:], drawn[first:]) if found["planted"]]
    return entries, sorted({line for found in drawn[:first] for line in found["cut"]})


def run_outputs(seen: Seen, out: Path = OUT, draw: bool = True, exempt_file: Path = WEB / "qa/exempt/chat.json",
                expect_file: Path = WEB / "qa/expect/chat.json") -> dict:
    """Writes list.json, presses.json, pictures.json and findings.json into `out`; returns what is wrong and what is missing."""
    out.mkdir(parents=True, exist_ok=True)
    (out.parent / ".gitignore").write_text("*\n")
    load = lambda file: json.loads(file.read_text()) if file.exists() else {}
    found = listed(bot.ROUTES, COMMANDS)
    exempt = load(exempt_file)
    groups, index = grouped(seen)
    shown = lambda page_key: f"pictures/page-{index[page_key]}.png" if page_key in index else None
    presses = [{"place": p["place"], "scene": p["scene"], "how": f"tap {p['label']}", "sent": p["sent"], "dead": p["dead"], "console": p["console"],
                "before": shown(p["before"]), "pressed": None, "after": shown(p["after"])} for p in seen.presses]
    entries, cut = pictures(seen, groups, out) if draw else ([], [])
    findings = {
        "missing": missing(found, seen, exempt),
        "refused": seen.refused,
        "errors": sorted({f"{p['place']} ({p['scene']}): {line}" for p in seen.presses for line in p["console"]}),
        "dead": sorted({f"{p['place']}: {p['label']}" for p in seen.presses if p["dead"]}),
        "expect": expected(seen.presses, load(expect_file)),
        "cut": cut,
        "undrawn": [line for line in seen.lines.missing() if line not in exempt] if seen.lines else [],
        "exempt": f"{len(exempt)} of {len(found)}",
    }
    for name, value in (("list", found), ("presses", presses), ("pictures", entries), ("findings", findings)):
        (out / f"{name}.json").write_text(json.dumps(value, indent=1, default=str))
    return findings


def sheets(out: Path = OUT) -> None:
    """The packs of the lookers, put together by the sheets of the web app (contracts 30.6)."""
    subprocess.run(["node", str(WEB / "qa/sheets.mjs"), "--from", str(out / "pictures.json")], check=True, timeout=900, cwd=WEB)
