"""Past Claude Code chats of a folder (what `claude --resume` offers), read from ~/.claude/projects.

Each chat is ~/.claude/projects/<folder with every non-alphanumeric char as '-'>/<session id>.jsonl.
Title, like /resume shows it: /rename title > agent name > AI title > summary > first prompt.
"""
from __future__ import annotations

import json
import re
from dataclasses import dataclass
from pathlib import Path

PROJECTS = Path.home() / ".claude" / "projects"
TITLE_KEYS = ("customTitle", "agentName", "aiTitle", "summary")  # best first


@dataclass
class Chat:
    id: str        # session id (the .jsonl name), for --resume
    title: str
    mtime: float   # last activity


def project_dir(folder: Path, projects: Path = PROJECTS) -> Path:
    return projects / re.sub(r"[^A-Za-z0-9]", "-", str(folder))


def _prompt_text(entry: dict) -> str | None:
    """Text of a prompt; None for tool results, meta and command wrappers (<command-name>,
    <local-command-stdout>, <system-reminder> …). Not filtered on entrypoint: phone (Remote Control)
    chats are "sdk-cli" just like `claude -p` runs."""
    if entry.get("isMeta") or entry.get("isSidechain"):
        return None
    content = (entry.get("message") or {}).get("content")
    if isinstance(content, list):
        content = " ".join(b.get("text", "") for b in content if isinstance(b, dict) and b.get("type") == "text")
    text = " ".join(str(content or "").split())
    return text if text and not text.startswith("<") else None


def read_chat(path: Path, folder: Path) -> Chat | None:
    """The chat in `path`, or None if it has no prompt (empty or title-only stubs) — or it belongs
    to another folder that encodes to the same dir name ("a b" / "a-b")."""
    titles: dict[str, str] = {}
    first = None
    try:
        with path.open(errors="replace") as f:
            for line in f:
                # cheap substring checks first: transcripts run to MBs of tool output
                if first is None and '"type":"user"' in line:
                    try:
                        entry = json.loads(line)
                    except json.JSONDecodeError:  # a line claude is still writing
                        continue
                    if entry.get("type") == "user" and entry.get("cwd") == str(folder):
                        first = _prompt_text(entry)
                elif any(f'"{k}"' in line for k in TITLE_KEYS):
                    try:
                        entry = json.loads(line)
                    except json.JSONDecodeError:
                        continue
                    for k in TITLE_KEYS:
                        if isinstance(entry.get(k), str) and entry[k].strip():
                            titles[k] = " ".join(entry[k].split())  # later wins: a rename replaces the old title
        mtime = path.stat().st_mtime
    except OSError:  # deleted while we read
        return None
    if first is None:
        return None
    return Chat(path.stem, next((titles[k] for k in TITLE_KEYS if k in titles), first), mtime)


def list_chats(folder: Path, limit: int = 50, projects: Path = PROJECTS) -> list[Chat]:
    """Up to `limit` resumable chats of `folder`, newest first."""
    files = sorted(project_dir(folder, projects).glob("*.jsonl"), key=lambda p: p.stat().st_mtime, reverse=True)
    chats = []
    for path in files:
        if chat := read_chat(path, folder):
            chats.append(chat)
            if len(chats) == limit:
                break
    return chats
