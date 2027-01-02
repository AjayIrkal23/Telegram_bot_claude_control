"""What a press may send to a PC, held against vpc/web/qa/expect/chat.json. That file is written from the specification: its keys are the
kinds of the buttons (`route:<kind>`, for the messages of vpc-root `route:vpc:<verb>`), and "@n" in it is the n-th part of the button's own
data. So a button that acts on another PC, folder or device than the one it names is found on every page it stands on."""
from __future__ import annotations

from pathlib import Path

from agent import mark

LOOKS = {"info", "projects", "folder", "find", "chats", "running", "session", "tail", "whoami", "github", "github_result", "targets", "kept_files",
         "keep_files", "vpc:status", "vpc:devices"}      # keep_files: the bots' own copy of a question, contracts 26
HOME = "Home folder"                                     # the folder behind the key "~" in world.py


def looks(one: dict) -> bool:
    """It changes nothing on the PC. An action that is not known here counts as one that does."""
    return one["id"] in LOOKS or one["id"] == "vpc:chat_files" and one["args"].get("do") == "open"


def fits(wanted, got, parts: list[str]) -> bool:
    if wanted == "*":
        return True
    if isinstance(wanted, str) and wanted.startswith("@"):
        part, text = parts[int(wanted[1:])], str(got)
        name = Path(text).name
        return part in {text, mark(text), mark(name)} or part == "~" and name == HOME or part == "-" and got is None
    if isinstance(wanted, dict):
        return isinstance(got, dict) and wanted.keys() == got.keys() and all(fits(value, got[key], parts) for key, value in wanted.items())
    if isinstance(wanted, list):
        return isinstance(got, list) and len(wanted) == len(got) and all(fits(a, b, parts) for a, b in zip(wanted, got))
    return wanted == got


def key_of(data: str, expect: dict) -> str:
    """The key with the most parts of the button's data."""
    parts = data.split(":")
    return next((key for n in range(len(parts), 0, -1) if (key := "route:" + ":".join(parts[:n])) in expect), f"route:{parts[0]}")


def expected(presses: list[dict], expect: dict) -> list[str]:
    """What was sent and is not named, and what is named and never was sent."""
    faults, met = [], set()
    for press in presses:
        key, parts = key_of(press["data"], expect), press["data"].split(":")
        for one in [one for one in press["sent"] if not looks(one)]:
            found = next((n for n, wanted in enumerate(expect.get(key, [])) if fits(wanted, one, parts)), None)
            met.add((key, found))
            if found is None:
                faults.append(f"{key} ({press['place']}, {press['scene']}) sends {one} that qa/expect/chat.json does not name")
    return [*dict.fromkeys(faults), *(f"{key} never sends {wanted}, which qa/expect/chat.json names"
                                      for key, listed in expect.items() for n, wanted in enumerate(listed) if (key, n) not in met)]
