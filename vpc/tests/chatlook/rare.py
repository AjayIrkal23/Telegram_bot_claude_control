"""What stands in the chat only after something went wrong, or in a state that no scenario of world.py is in: drawn with the page functions
themselves, with the words that their flows give them. The flows are tested in the bot's own tests; here it is looked at."""
from __future__ import annotations

import time

import files_views as F
import github
import login_views as L
import project_views as P
import session_views as S
import views as V
import vpc_plain
import vpc_views as A
from fakeassist import RESULT, STATUS
from fakechat import FRESH, INFO, SESSION
from pcs import Offline

LONG = "CONVEYOR-SIGMA-AND-PUMPING-FINAL"           # capitals take the most room on a button
OFF = "Docketrun Assist is not running on girni."
MB, GB = 10**6, 10**9


def _app(view: str) -> str:
    return f"https://pc.example.test/tg/?pc=girni&view={view}"


def _file(name: str, size: int = 4 * MB, **more) -> dict:
    return {"name": name, "size": size, **more}


def _row(name: str, size: int, kind: str = "file", marked: bool = False) -> dict:
    return {"id": name, "name": name, "type": kind, "size": size, "marked": marked}


def _folder(rows: list, label: str = "Pictures", marked: dict | None = None) -> dict:
    return {"until": 1_766_460_000, "id": "f1", "label": label, "up": "f0", "page": 0, "pages": 1, "rows": rows, "marked": marked or {"n": 0, "bytes": 0}}


def _device(label: str, door: str, ago: float, ident: str) -> dict:
    return {"id": ident * 16, "label": label, "door": door, "browser": None if door == "tg" else "Chrome on Windows", "last_used": time.time() - ago}


def pages() -> list[tuple[str, list]]:
    """(text, rows) of pages of the panel."""
    now, session = time.time(), {**SESSION, "since": time.time() - 5400}
    twins = [_device("Chrome on Windows", "web", 3 * 86400, "a"), _device("Chrome on Windows", "web", 40, "b"), _device("Pixel 9", "tg", 700, "c")]
    question = {"id": "0000aaaa", "target": ("girni", "in")}
    chats = [{"id": f"i{n}", "title": title, "mtime": now - age} for n, (title, age) in enumerate((
        ("Fix the login of the web app and the mail that never comes", 200), ("Weekly report", 3 * 3600), ("Move the counters to the new server", 9 * 86400),
        ("Why does the camera of gate five stop at night, and what helps", 140 * 86400), ("", 400 * 86400)))]
    return [
        V.home([("mercy", RuntimeError("tmux does not answer on this PC."))]),
        V.home([("mercy", RuntimeError("tmux does not answer on this PC.")), ("girni", "not reached from here")]),
        V.home([("mercy", {**INFO, "sessions": None, "github": None}), ("girni", None)], note="lab is off the list."),
        V.home([("mercy", FRESH)]),
        V.broke(None, "Telegram did not take this page: message is too long", "h"),
        V.trouble("girni", RuntimeError("tmux does not answer on this PC."), "ss:girni:0"),
        V.trouble("girni", Offline("girni"), "ss:girni:0"),
        V.pc_page("girni", {**INFO, "sessions": None, "github": None}, guard=False),
        V.guard_down("girni", "only girni itself can ask it, and the chat is on mercy now"),
        P.projects("girni", {"root": "/home/me/Documents", "names": []}),
        P.projects("girni", {"root": "/r", "names": [LONG, "DOCKETRUN_LAB", "PEOPLE_COUNT", "Telegram_bot_claude_control", "Work-at-height", " ", "a&b <c>"]}),
        P.chats("girni", LONG, "k", chats),
        S.starting("girni", LONG, f"Resuming “{chats[0]['title'][:49]}…”", 12),
        S.session("girni", {**session, "label": LONG, "url": None}, "● Running, but no link after 30 s.", V.back("Projects", "l:girni:0"),
                  "Do you trust the files in this folder?\n❯ 1. Yes, proceed\n  2. No, exit"),
        S.session("girni", session, "● Already running. Stop it first to resume another chat.", V.back("Projects", "l:girni:0")),
        S.output("girni", {**session, "label": LONG, "tail": "⏺ Running the tests.\n  ⎿  42 passed\n\n❯ "}),
        S.listing("girni", [{**session, "label": LONG}, {**session, "label": LONG, "name": "rc-2", "dead": True}, {**session, "label": "api", "name": "rc-3", "dead": True}]),
        S.stopping("girni", "api"),
        S.failed("girni", "api", L.to_install("claude"), "sh: claude: not found", "n:girni:k"),
        S.failed("girni", "api", "error: unknown option", "claude remote-control\nerror: unknown option\nSee claude --help", "n:girni:k"),
        L.login_stands("girni", "gone", ""),
        L.logged_in("girni", "Logged in as me@example.com", 3, 1),
        L.github_done("girni", "failed", None, f"✓ Authentication complete.\n{github.GIT_NOT_SET}"),
        L.github_done("girni", "gone", None, ""),
        A.status("girni", {"on": False}),
        A.status("girni", {**STATUS, "links": 0, "speed": None, "cpu": None, "temp_c": None}),
        A.status("girni", {**STATUS, "cpu": 100, "ram_used": 125, "ram_total": 125, "disk_pct": 98, "temp_c": 92, "rx_bps": 104_000_000, "tx_bps": 9_900_000,
                           "speed": {**RESULT, "time": now - 2 * 86400},
                           "viewers": [{"label": "Ajay's phone", "screen": True, "terminal": True}, {"label": "Chrome on Windows", "terminal": True}]}),
        A.testing("girni"),
        A.ask_speed("girni", 460, "m"),
        A.speed_result("girni", {"down_mbps": 943.2, "up_mbps": None}),
        A.failed("girni", OFF, "vs:girni"),
        A.devices("girni", {"browser_door": True, "rows": twins}, None),
        A.ask_remove("girni", twins[0], "m", A.apart(twins[0], twins)),
        A.devices("girni", {"browser_door": False, "rows": []}, None),
        A.locked("girni", [], [], [], [], [], "m"),
        A.locked("girni", ["girni"], ["mercy"], ["studio"], ["lab"], [], "m"),
        A.locked("girni", [], [], ["mercy"], [], [OFF], "m"),
        A.overview([("mercy", {**STATUS, "on": False}), ("girni", {**STATUS, "links": 0}), ("studio", False), ("lab", None), ("atlas", "atlas did not answer in time.")]),
        vpc_plain.status("girni", {**INFO, "disk_pct": None}),
        F.question("girni", {"id": "0000aaaa", "files": [_file("plan.pdf"), _file("photo.jpg", 600), _file("film-1.mp4", 40 * MB), _file("film-2.mp4", 300 * MB)]},
                   [("girni", [{"key": "in", "label": "From Telegram"}, *({"key": f"k{n}", "label": f"Pictures {n}"} for n in range(11))])], ["mercy"], _app, True, ["studio", "lab"]),
        F.question("girni", {"id": "0000aaaa", "files": [_file("photo.jpg", 600)]}, [], [], _app, False),
        F.question("girni", {"id": "0000aaaa", "old": True, "given": ["studio", "lab"], "files": [_file("plan.pdf"), _file("photo.jpg", 600)]},
                   [("girni", [{"key": "in", "label": "From Telegram"}])], [], _app, False),
        F.progress("girni", 2, 5, _file("a-very-long-name-of-a-film-that-goes-on-and-on.mp4")),
        F.result("girni", question | {"files": [_file("report.pdf", saved={"folder": "/home/me/Documents/From Telegram", "name": "report (2).pdf"}),
                                                _file("film.mp4", saved={"folder": "/home/me/Videos", "name": "film.mp4", "pc": "studio"}),
                                                *(_file(f"n{n}.txt", why=f"The file is not there any more ({n}).") for n in range(7))]}, _app),
        F.cancelled(1),
        F.cancelled(3),
        F.folder("girni", _folder([]), False),
        F.folder("girni", _folder([_row("2026", 0, "dir"), _row("Drone over the coke oven.mp4", 2 * GB), _row("plan.pdf", 900, marked=True), _row("Übersicht.txt", 1)],
                                  "Pictures of the coke oven and the new conveyor", {"n": 1, "bytes": 900}), False),
        F.sending("girni"),
        F.lost("girni", "The bot was started again while files were going out."),
    ]


def notes() -> list[tuple[str, tuple]]:
    """(text, rows) of what comes beside the panel when he has moved on; each has an OK besides."""
    who = f"{V.bold('api')} on {V.bold('girni')}"
    return [
        S.ready_note("girni", "api", "https://claude.ai/code/session"),
        S.ready_note("girni", LONG, None),
        (S.failed_note("girni", "api", L.to_install("claude")), ()),
        (f"✓ Stopped {who}.", ()),
        (L.claude_note("girni", "ok"), ()),
        (L.claude_note("girni", "failed"), ()),
        (L.unknown_note("girni", "tmux does not answer on this PC."), ()),
        (L.stopped_note("girni", 2), ()),
        (L.not_stopped_note("girni"), ()),
        *((L.github_note("girni", state, "octo"), ()) for state in ("ok", "pending", "gone", "failed")),
        (L.github_note("girni", "failed", None, github.GIT_NOT_SET), ()),
        (A.not_done("girni", "Remove it", OFF), ()),
    ]
