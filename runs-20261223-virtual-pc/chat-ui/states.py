"""Every state of the panel, built by the bot's own view functions. The data is sample data."""
from __future__ import annotations

import time

import face_guard
import login_views as L
import project_views as P
import session_views as S
import views as V
from pcs import Offline

NOW = time.time()
MERCY = {"account": "owner@example.com (Max)", "logged_in": True, "github": "owner-gh", "sessions": 2, "free_gb": 19, "total_gb": 31,
         "busy": 12}
GIRNI = {"account": "owner@example.com (Max)", "logged_in": True, "github": "owner-gh", "sessions": 0, "free_gb": 96, "total_gb": 125,
         "busy": 41}
FRESH = {**GIRNI, "account": "nobody (logged out)", "logged_in": False, "github": ""}
NAMES = ["agentic-mercy", "BNI", "claude-ecc-merge", "DOCKETRUN_EC2", "face_detect", "infra-ai", "NVR-Exports", "PPL_COUNT", "raisin",
         "rms-telegram-control", "rokotoko", "SLR_VIDEOS", "Telegram_bot_claude_control", "TokenEconomizer",
         "tradingview-pair-presets", "agentic-mercy-launch", "docketrun-compute-redesign-deck", "gps-monitor"]
LISTING = {"root": "/home/mercy/CODE_FILES", "names": sorted(NAMES, key=str.lower)}
CHATS = [{"id": f"c{i}", "title": title, "mtime": NOW - age} for i, (title, age) in enumerate((
    ("Fix the camera reconnect after suspend", 7200), ("Add a speed test to the panel", 86400 * 1.2), ("Why does the build fail on girni", 86400 * 2),
    ("Two PCs, one bot", 86400 * 2), ("Review the login flow", 86400 * 3), ("Memory leak in the lock daemon", 86400 * 5),
    ("Release notes", 86400 * 8), ("Old: first prototype of the guard with OpenCV", 86400 * 40), ("Camera settings", 86400 * 41),
    ("First run", 86400 * 60)))]
URL = "https://claude.ai/code/session_sample"


def live(label: str = "face_detect", **more) -> dict:
    return {"name": f"rc-{label}", "folder": f"/home/mercy/CODE_FILES/{label}", "label": label, "dead": False, "url": URL,
            "since": NOW - 7200, "tail": "", **more}


TAIL = ("⏺ Running the tests for the camera module.\n  ⎿  42 passed in 3.1s\n────────────────────────────────────\n\n"
        "⏺ The reconnect works again. The daemon now reopens the device\n  after suspend instead of keeping the dead handle.\n"
        "────────────────────────────────────\n> \n────────────────────────────────────\n  Remote Control active        /help")
SESSIONS = [live(), live("Telegram_bot_claude_control"), live("PPL_COUNT"), live("SLR_VIDEOS", dead=True)]
GUARD = face_guard.status_text({"state": "locked", "reason": "no known face for 20 s", "since": NOW - 1500, "override_until": 0,
                                "camera": {"status": "ok"}, "faces": []})
PAUSED = face_guard.status_text({"state": "paused", "reason": "unlocked from Telegram", "since": NOW - 30, "override_until": NOW + 3570,
                                 "camera": {"status": "ok"}, "faces": [{"name": "owner", "score": 0.91}, {"name": None, "score": 0.31}]})
SCREEN = "Login successful.\nEmail: owner@example.com\nOrganization: Sample\nPlan: Claude Max"


def home(mercy=None, girni=None, **more) -> tuple:
    return V.home([("mercy", mercy), ("girni", girni)], **more)


def ready(label: str, state: str, url: str | None = URL) -> tuple:
    return S.session("mercy", live(label, url=url, since=0), state, V.back("Projects", "l:mercy:0"))


GROUPS = {
    "01-start": [
        ("/start: shown at once", {"page": home()}),
        ("mercy has answered", {"page": home(MERCY)}),
        ("both online, girni new", {"page": home(MERCY, FRESH)}),
        ("girni does not answer", {"page": home(MERCY, Offline("girni"))}),
        ("no PC answers", {"page": home(Offline("mercy"), Offline("girni"))}),
        ("error on a PC, typed before a PC", {"page": home(MERCY, RuntimeError("no module named 'httpx'"),
                                                           note="Tap a PC first, then type a name to search.")}),
    ],
    "02-pc": [
        ("mercy", {"page": V.pc_page("mercy", MERCY, guard=True)}),
        ("girni, not logged in", {"page": V.pc_page("girni", FRESH, guard=False)}),
        ("girni, GitHub slow", {"page": V.pc_page("girni", {**GIRNI, "github": None}, guard=False), "toast": "Updated"}),
        ("a slow PC", {"page": V.waiting("girni")}),
        ("gone offline in the middle", {"page": V.offline("girni", "l:girni:0")}),
        ("an action failed", {"page": V.broke("mercy", "[Errno 28] No space left on device: '/home/mercy/.claude.json'", "n:mercy:x")}),
    ],
    "03-projects": [
        ("projects", {"page": P.projects("mercy", LISTING)}),
        ("projects, page 2", {"page": P.projects("mercy", LISTING, 1)}),
        ("typed 'ago'", {"page": P.projects("mercy", LISTING, 0, "ag")}),
        ("typed, no match", {"page": P.projects("mercy", LISTING, 0, "invoice")}),
        ("no projects yet", {"page": P.projects("girni", {"root": "/home/docketrun/Documents/CODE_FILES", "names": []})}),
        ("a folder", {"page": P.project("mercy", "Telegram_bot_claude_control", "k")}),
    ],
    "04-resume": [
        ("Claude at ~", {"page": P.project("mercy", "Home folder", "~")}),
        ("past chats", {"page": P.chats("mercy", "face_detect", "k", CHATS)}),
        ("no past chats", {"page": P.chats("girni", "PPL_COUNT", "k", [])}),
        ("starting", {"page": S.starting("mercy", "face_detect", "Starting Claude", 8)}),
        ("resuming", {"page": S.starting("mercy", "face_detect", "Resuming “Fix the camera reconnect after suspend”")}),
        ("ready", {"page": ready("face_detect", "● Started.")}),
    ],
    "05-session": [
        ("resumed", {"page": ready("face_detect", "● Resumed “Fix the camera reconnect after suspend”.")}),
        ("already running", {"page": ready("Telegram_bot_claude_control", "● Already running. Stop it first to resume another chat.")}),
        ("no link after 30 s", {"page": S.session("mercy", live(url=None, since=0), "● Running, but no link after 30 s.",
                                                  V.back("Projects", "l:mercy:0"),
                                                  "Connecting to claude.ai…\nStill waiting for the server")}),
        ("claude exited", {"page": S.failed("mercy", "raisin", "Error: You must be logged in to use Remote Control.",
                                            "Loading settings\nChecking the workspace\nError: You must be logged in to use Remote Control.\n"
                                            "Run claude auth login first.", "n:mercy:x")}),
        ("could not start", {"page": S.failed("girni", "PPL_COUNT", "Could not start: tmux: command not found", "", "n:girni:x")}),
        ("a session, from the list", {"page": S.session("mercy", live())}),
    ],
    "06-work": [
        ("output", {"page": S.output("mercy", live(tail=TAIL))}),
        ("sessions", {"page": S.listing("mercy", SESSIONS)}),
        ("no sessions", {"page": S.listing("girni", [])}),
        ("stop asks first", {"page": S.ask_stop("mercy", live())}),
        ("stopping, tapped twice", {"page": S.stopping("mercy", "face_detect"), "toast": "Already stopping it."}),
        ("an ended session", {"page": S.session("mercy", live("SLR_VIDEOS", dead=True))}),
    ],
    "07-claude": [
        ("Claude login", {"page": L.account("mercy", "owner@example.com (Max)")}),
        ("logged out", {"page": L.account("girni", "nobody (logged out)")}),
        ("switch: the email", {"page": L.email_step("girni")}),
        ("not an address", {"page": L.email_step("girni", wrong=True)}),
        ("the link", {"page": L.code_step("girni", "owner@example.com", "https://claude.com/cai/oauth/authorize?x=1")}),
        ("not the code", {"page": L.code_step("girni", "owner@example.com", "https://claude.com/x", wrong=True)}),
    ],
    "08-claude-end": [
        ("logged in, old sessions", {"page": L.logged_in("girni", SCREEN, 2, int(NOW))}),
        ("stop them asks first", {"page": L.ask_old("girni", int(NOW))}),
        ("old sessions stopped", {"page": L.stopped_old("girni", 2)}),
        ("login failed", {"page": L.login_stands("girni", "failed", "OAuth error: invalid code")}),
        ("claude still busy", {"page": L.login_stands("girni", "pending", "Paste code here if prompted >")}),
        ("no link from claude", {"page": L.no_link("girni", "zsh: command not found: claude")}),
    ],
    "09-github": [
        ("GitHub", {"page": L.github("mercy", "owner-gh")}),
        ("GitHub did not answer", {"page": L.github("girni", None)}),
        ("the one-time code", {"page": L.github_code("girni", "AB12-CD34", NOW + 900)}),
        ("logged in", {"page": L.github_done("girni", "ok", "owner-gh", "")}),
        ("the code ran out", {"page": L.github_done("girni", "pending", None, "")}),
        ("gh refused", {"page": L.github_done("girni", "failed", None, "error: authorization was denied")}),
    ],
    "10-guard-notes": [
        ("Face Guard", {"page": V.guard("mercy", GUARD)}),
        ("after Unlock", {"page": V.guard("mercy", PAUSED, "✓ Unlock sent."), "toast": "Updated"}),
        ("the daemon is down", {"page": V.guard_down("mercy", "All connection attempts failed")}),
        ("notes beside the panel", {"page": S.listing("mercy", SESSIONS), "notes": [
            (S.ready_note("mercy", "face_detect", URL)[0], [*S.ready_note("mercy", "face_detect", URL)[1], [V.button("OK", "k")]]),
            (S.failed_note("girni", "PPL_COUNT", "Error: not logged in"), [[V.button("OK", "k")]])]}),
        ("Telegram slows us, old panel", {"page": V.pc_page("mercy", MERCY, guard=True), "toast": "Telegram asks to slow down. One moment.",
                                          "above": [("An old message of this bot.", [])]}),
        ("the / menu", {"page": V.pc_page("mercy", MERCY, guard=True),
                        "menu": [("start", "Your PCs"), ("projects", "Projects"), ("sessions", "Running sessions"), ("guard", "Face Guard")]}),
    ],
}
