"""Every message and notification of vpc-root, made by its own Notices with a core that is made up, and what the bot itself says beside
the panel. What would be sent is kept."""
from __future__ import annotations

from types import SimpleNamespace

import vpc_menu
from places import sentences
from vpc.root.notices import Notices

# What each of them is told. A method of Notices without a line here is reported as missing.
TOLD = {
    "paired": [("Ajay's phone", "Android")],
    "web_added": [("Office laptop", "aaaaaaaaaaaaaaaa")],
    "lockout": [("Five wrong PINs. The PIN is blocked for 15 minutes.",)],
    "signed_in": [({"browser": "Chrome on Windows", "id": "bbbbbbbbbbbbbbbb", "login": {"round": 1}},),
                  ({"browser": "Edge on Windows", "id": "cccccccccccccccc", "login": {"round": 1}, "control": True},),
                  *[({"browser": "Firefox on Linux", "id": "dddddddddddddddd", "login": {"round": 1}},)] * 4],     # the last is "… and more"
    "login_changed": [({"what": "set", "round": 1},), ({"what": "changed", "round": 2},), ({"what": "switched off", "round": 3},)],
    "guessing": [()],
    "login_ended": [("lab",)],
    "pin_set": [({"what": "set"},), ({"what": "changed"},)],
    "pc_joined": [("lab", "pc-lab.example.test")],
    "pc_left": [("lab",)],
    "pc_renamed": [("lab", "workbench")],
    "locked_by": [("lab",)],
    "reverted": [("The change of the firewall",), ("The new network address", True)],
    "code_changed": [()],
    "damaged": [(["pins.json", "devices.json"],)],
    "forward": [("Thunderbird", "New mail from Ravi", "Can we meet at four?", True)],
    "watched": [("job", "The upgrade on mercy has finished.", "activity", "job:1", False), ("disk", "The disk of mercy has 4 GB left.", "overview", "disk:/", True)],
    "asked": [({"req": "r1", "browser": "Firefox on Linux", "origin": "https://pc.example.test", "same": True, "others": 2},),
              ({"req": "r2", "browser": "Safari on an iPhone", "origin": "https://pc.example.test", "same": None, "others": 0},)],
}


def beside(pc: str) -> dict[str, str]:
    """What the bot says by itself, filled in: {place: text}."""
    given = {"pc": pc, "name": "lab", "what": "Stop a session", "sent": "“/status”, “report the build”, 3 files", "host": "hooks.example.test"}
    return {f"said:{name}": text.format_map(given) for name, text in sentences().items()} | {"menu button": vpc_menu.FOREIGN}


def said(pc: str) -> list[dict]:
    """[{"name", "text", "buttons": [[{...}]] | None, "push": {...} | None}] of every method that sends something."""
    found: list[dict] = []
    name = ""
    notices = Notices.__new__(Notices)
    store = SimpleNamespace(state={"web": {"sounds": []}, "announced": "", "code": "0"}, edit_quietly=lambda *a: None)
    notices.core = SimpleNamespace(login=SimpleNamespace(first="pin"), guesses=SimpleNamespace(wrong_hour=lambda: 12), store=store, push=True)
    notices.config = SimpleNamespace(pc=pc, host="pc.example.test", owner_ids=[1])
    notices.clock = SimpleNamespace(now=lambda: 1000.0, wall=lambda: 1_766_400_000.0)
    notices.api = SimpleNamespace(on=True)
    notices._asked, notices._times = {}, {}

    def put(method, payload, box=None, told=None):
        if method == "sendMessage":
            keys = payload.get("reply_markup") or {}
            found.append({"name": name, "text": payload["text"], "buttons": keys.get("inline_keyboard"), "push": None})

    def push(text, silent, kind, view, mark):
        note = {"name": name, "text": None, "buttons": None, "push": {"kind": kind, "text": text, "view": view, "silent": silent}}
        found.extend([] if note in found else [note])           # four sign-ins of one browser say the same four times
        return {}

    notices._put, notices._push = put, push
    for name, calls in TOLD.items():
        for args in calls:
            getattr(notices, name)(*args)
        if name == "asked":
            notices.over()
    return found
