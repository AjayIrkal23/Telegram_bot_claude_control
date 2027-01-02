"""PCs that have Docketrun Assist, for the tests of its pages in the chat: what their agents answer, and what was asked of them. No tests in here."""
import json
import time

import agent
from fakechat import INFO, known_as

MERCY, GIRNI = "pc.docketrun.in", "pc-girni.docketrun.in"
RESULT = {"down_mbps": 72.0, "up_mbps": 50.5, "idle_ms": 12.0, "loss_pct": 0.0, "bytes_down": 130_000_000, "bytes_up": 30_000_000}
STATUS = {"on": True, "links": 6, "host": MERCY, "cpu": 12, "ram_used": 14, "ram_total": 30, "disk_pct": 61, "temp_c": 41,
          "rx_bps": 210_000, "tx_bps": 30_000, "viewers": [], "change": None, "speed": RESULT, "devices": 2, "browser_door": True}
DEVICES = {"browser_door": True, "rows": [
    {"id": "aaaaaaaaaaaaaaaa", "label": "Ajay's phone", "door": "tg", "phone": True, "origin": "https://pc.docketrun.in", "browser": None,
     "ago": 120},
    {"id": "bbbbbbbbbbbbbbbb", "label": "Office <laptop>", "door": "web", "phone": False, "origin": "https://pc.docketrun.in",
     "browser": "Chrome on Windows", "ago": 3 * 86400}]}
ANSWERS = {"status": STATUS, "devices": DEVICES, "speed": RESULT, "remove": True, "remove_browsers": True, "close_door": True,
           "lock_all": True, "off": True, "deny_web": True}
CHANGING = {"remove", "remove_browsers", "close_door", "lock_all", "off", "deny_web"}


def _now(answer):
    """The times of an answer are taken at the request: in a long run minutes pass between the import of this module and its use."""
    RESULT["time"] = int(time.time()) - 2 * 86400
    if isinstance(answer, dict):
        for row in answer.get("rows", ()):
            if "ago" in row:
                row["last_used"] = time.time() - row["ago"]
    return answer


def assist_on(pc, host: str, up: bool = True, **more) -> None:
    """`pc` has Docketrun Assist. pc.page is what its page answers (change it to take the app away), pc.app what the other requests
    answer, pc.asked what was asked besides the page."""
    pc.page = {"host": host, "up": up}
    pc.app = {**ANSWERS, "status": {**STATUS, "host": host}, **more}
    pc.asked = []
    known_as(pc.name, host=host)
    if pc.here:                 # the app is set up on the PC that the bot runs on: its agent.json is there
        agent.AGENT_JSON.write_text(json.dumps({"host": host}))

    def vpc(cmd, args=None):
        if cmd == "page":
            return dict(pc.page)
        pc.asked.append((cmd, args or {}))
        answer = pc.app[cmd]
        return _now(answer(**(args or {})) if callable(answer) else answer)

    pc.answers |= {"info": {**pc.answers.get("info", INFO), "vpc": pc.page}, "app_page": lambda: dict(pc.page), "vpc": vpc}


def changed(pc) -> list[str]:
    """What was asked of `pc` that changes it."""
    return [cmd for cmd, _ in pc.asked if cmd in CHANGING]


async def on_status(chat, pc: str = "mercy") -> None:
    await chat.command("/start")
    await chat.tap(pc)
    await chat.tap("Status")
