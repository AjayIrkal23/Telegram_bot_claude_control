"""The PCs that the chat is walked with: on, off, without the app, without a login, shared, with nothing running, with fifty
projects, one, two and five of them, and the ones where something goes wrong. Everything a PC answers is made up here; no message and
no request leaves this PC."""
import tempfile
import time
from pathlib import Path

import agent
import board
import face_guard
import github
import guard_ui
import login_views
import peerway
import ui
from agent import mark
from fakeassist import DEVICES, assist_on
from fakechat import CHATS, FRESH, INFO, OPENED, SESSION, FakePc, fill, folder, stand
from fakefiles import takes_files
from pcs import Offline
from test_send_out_ui import Files

NAMES = ("mercy", "girni", "studio", "lab", "atlas")
USUAL = ("api", "web", "a project with a very long folder name that goes on and on")
FIFTY = tuple(f"project-{i:02d}" for i in range(50))
LINK = "https://claude.ai/oauth/authorize?code=true&state=made-up"
GUARD = {"state": "locked", "reason": "no known face for 20 s", "since": time.time() - 1500, "override_until": 0, "camera": {"status": "ok"}, "faces": []}
TWO = {**DEVICES, "rows": [{**DEVICES["rows"][0], "ago": 3.2 * 3600}, DEVICES["rows"][1]]}     # hours: the minutes of a walk would show
TWELVE = {**TWO, "rows": [{**TWO["rows"][i % 2], "id": f"{i:016x}", "label": f"Device number {i}"} for i in range(12)]}
TROUBLE = RuntimeError("tmux does not answer on this PC.")
PAST = [{**chat, "mtime": time.time() - (7600 + n * 5000 + n ** 5 * 300)} for n, chat in enumerate(CHATS)]      # two hours to half a year ago
# Names as long as contracts allow them: what stands beside another button must not be cut.
LONG = ("workshop-computer-02", "measuring-room-north", "lab")


def half_past_six() -> int:
    """The next 18:30: a time on a page has to be the same at each run, or the picture is looked at anew."""
    now = time.localtime()
    moment = int(time.mktime((*now[:3], 18, 30, 0, 0, 0, -1)))
    return moment if moment > time.time() + 60 else moment + 86400


def answers(pc, *, names, running, login, busy=()) -> None:
    session = {**SESSION, "since": time.time() - 5400}
    sessions = [session, {**session, "name": "rc-web", "label": "web", "dead": True, "url": None, "tail": "error: ended"},
                *({**session, "name": f"rc-{name}", "label": name} for name in busy)] if running else []
    fill(pc, names=names, running=sessions, session=lambda key: next((s for s in sessions if mark(s["name"]) == key), None),
         tail="⏺ Running the tests.\n  ⎿  42 passed", stop={"state": "stopped"}, stop_older=1, clear=None,
         whoami="me@example.com (Max)" if login else "nobody (logged out)",
         github="octo" if login else "", github_login={"code": "AB12-CD34", "screen": ""},
         github_result={"state": "ok", "user": "octo", "screen": ""}, login={"url": LINK, "screen": ""},
         login_code={"result": "ok", "screen": "", "running": [], "at": 1}, open_chat=OPENED, chats=lambda path: PAST,
         find=lambda key: next((folder(n, next((s for s in sessions if s["label"] == n), None)) for n in names if mark(n) == key),
                               folder("Home folder") if key == "~" else None))


def files_app(changes: dict) -> object:
    """The answers about files that go out of a PC; `changes`: what of them goes wrong."""
    listing = Files()
    listing.until = half_past_six()
    for name in ("until", "result"):
        if name in changes:
            setattr(listing, name, changes[name])
    if not changes.get("lost"):
        return listing

    def lost(do, **args):
        if do == "send":
            raise Offline("mercy")
        return listing(do, **args)

    return lost


def make(monkeypatch, *, count=2, off=(), app=True, login=True, running=True, names=USUAL, files=True, more=None, assist=None, out=None,
         guard="up", gh=True, called=NAMES, busy=(), **_) -> list:
    """The PCs of one scenario, the first the one the bot runs on. `more`: other answers of every PC; `assist`: of their app;
    `out`: what goes wrong with files that go out; `busy`: projects with a session besides the usual two."""
    monkeypatch.setattr(ui, "ALLOWED", {1})

    async def face(method, path):
        if guard == "down":
            raise face_guard.Unreachable("nothing listens on its port")
        return GUARD

    async def forget(bot, owner, ident):
        return False            # Telegram does not take it: the page that says so has buttons of its own

    async def nothing(*args):
        return None

    async def home():
        return "pc.example.test"    # the list of the PCs is on the first: every other PC has a page of its own besides

    monkeypatch.setattr(face_guard, "call", face)
    monkeypatch.setattr(guard_ui.face_guard, "call", face)
    monkeypatch.setattr(github, "installed", lambda: gh)
    found = [FakePc(i, called[i], i == 0, info=(INFO if login and i == 0 else FRESH if not login else {**INFO, "sessions": 0}))
             for i in range(count)]
    stand(monkeypatch, *found)
    # a file of its own: the one of the scenario before would say that the app is on this PC
    monkeypatch.setattr(agent, "AGENT_JSON", Path(tempfile.mkdtemp(dir=agent.AGENT_JSON.parent), "agent.json"))
    monkeypatch.setattr(board, "forget", forget)
    monkeypatch.setattr(peerway, "forget", nothing)
    monkeypatch.setattr(peerway, "home", home)
    for i, pc in enumerate(found):
        if pc.name in off:
            pc.answers.clear()
            continue
        answers(pc, names=names, running=running, login=login, busy=busy)
        host = f"pc{'-' + pc.name if i else ''}.example.test"
        if files:
            takes_files(pc, "Downloads", host=host if app else None)
        if app:
            given = {"chat_files": files_app(out or {}), "not_me": {"done": "now"}, "login_off": True, "devices": TWO,
                     "status": {"on": True, "links": 2, "host": host, "cpu": 12, "ram_used": 14, "ram_total": 30, "disk_pct": 61,
                                "temp_c": 41, "rx_bps": 210_000, "tx_bps": 30_000, "change": None, "speed": None, "devices": 2,
                                "browser_door": True, "viewers": [{"label": "Ajay's phone", "screen": True, "terminal": False}]}}
            assist_on(pc, host, **given | (assist or {}))
        pc.answers |= more or {}
    return found


SCENARIOS = {
    "two PCs": {},
    "one PC": {"count": 1},
    "five PCs": {"count": 5},
    "long names": {"count": 3, "called": LONG, "off": (LONG[1],), "busy": USUAL[2:]},
    "girni off": {"off": ("girni",)},
    "girni off and no app": {"off": ("girni",), "app": False},
    "without the app": {"app": False},
    "without a login": {"login": False, "running": False},
    "nothing running": {"running": False, "names": ()},
    "fifty projects": {"names": FIFTY},
    "app is off on girni": {"app_off": ("girni",)},
    "logins that fail": {"more": {"whoami": login_views.UNKNOWN, "github": None, "login": {"url": "", "screen": "claude said nothing"},
                                  "github_login": {"code": "", "screen": "gh said nothing"}}},
    "programs missing": {"gh": False, "more": {"whoami": login_views.UNKNOWN, "github": None, "github_login": {"code": "", "screen": "sh: gh: not found"},
                                               "login": {"url": "", "screen": "sh: claude: not found"}}},
    "a login that waits": {"more": {"login_code": {"result": "pending", "screen": "still checking"}}},
    "sessions of the old account": {"broken": True, "more": {"github": "", "github_result": {"state": "failed", "user": None, "screen": "error: denied"},
                                             "login_code": {"result": "ok", "screen": "", "running": [SESSION], "at": 1}}},
    "a login that stands": {"more": {"login_code": {"result": "failed", "screen": "Invalid code"}}},
    "sessions that fail": {"broken": True, "more": {"chats": lambda path: [], "open_chat": {**OPENED, "url": None, "state": "exited", "tail": "error: unknown option"}}},
    "sessions that are stopped": {"more": {"open_chat": {**OPENED, "url": None, "state": "stopped"}}},
    "a PC in trouble": {"broken": True, "guard": "down", "more": {op: TROUBLE for op in ("projects", "running", "whoami", "github", "find")},
                        "assist": {"status": TROUBLE, "lock_all": TROUBLE, "devices": TROUBLE}},
    "files that do not go out": {"out": {"result": {"failed": ["n1.txt"], "why": "Telegram did not answer in time.", "too_large": ["film.mp4"]}}},
    "files not allowed": {"out": {"until": None}},
    "a PC goes while files go out": {"out": {"lost": True}},
    "many devices": {"assist": {"devices": TWELVE}},
}


def scenario(monkeypatch, name: str) -> list:
    given = dict(SCENARIOS[name])
    down = given.pop("app_off", ())
    found = make(monkeypatch, **given)
    for pc in found:
        if pc.name in down:
            pc.page["up"] = False
    return found
