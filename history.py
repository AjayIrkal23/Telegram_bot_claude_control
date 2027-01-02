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
CUT = 200   # characters of the name of a folder there, after which claude cuts it (looked up with 2.1.358)


@dataclass
class Chat:
    id: str        # session id (the .jsonl name), for --resume
    title: str
    mtime: float   # last activity


def project_dir(folder: Path, projects: Path = PROJECTS) -> Path:
    """Where claude keeps the chats of `folder`. It counts as JavaScript does: a character beyond U+FFFF, an emoji for one, is two."""
    return projects / re.sub(r"[^A-Za-z0-9]", lambda c: "--" if ord(c[0]) > 0xFFFF else "-", str(folder))


def _files(folder: Path, projects: Path) -> list[Path]:
    """The chat files of `folder`. Claude cuts a longer name and puts a hash of the path behind it; folders that begin alike are
    all looked at then, and read_chat() keeps the chats of this one."""
    kept = project_dir(folder, projects)
    folders = [kept] if len(kept.name) <= CUT else projects.glob(f"{kept.name[:CUT]}-*")
    return [file for one in folders for file in one.glob("*.jsonl")]


def _entry(line: str) -> dict:
    """One line of a chat; empty when claude is still writing it, or when it is no object."""
    try:
        entry = json.loads(line)
    except ValueError:
        return {}
    return entry if isinstance(entry, dict) else {}


def _prompt_text(entry: dict) -> str | None:
    """Text of a prompt; None for tool results, meta and command wrappers (<command-name>,
    <local-command-stdout>, <system-reminder> …). Not filtered on entrypoint: phone (Remote Control)
    chats are "sdk-cli" just like `claude -p` runs."""
    if entry.get("isMeta") or entry.get("isSidechain"):
        return None
    message = entry.get("message")
    content = message.get("content") if isinstance(message, dict) else None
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
                    entry = _entry(line)
                    if entry.get("type") == "user" and entry.get("cwd") == str(folder):
                        first = _prompt_text(entry)
                elif any(f'"{k}"' in line for k in TITLE_KEYS):
                    entry = _entry(line)
                    for k in TITLE_KEYS:
                        if isinstance(entry.get(k), str) and entry[k].strip():
                            titles[k] = " ".join(entry[k].split())  # later wins: a rename replaces the old title
        mtime = path.stat().st_mtime
    except OSError:  # deleted while we read
        return None
    if first is None:
        return None
    return Chat(path.stem, next((titles[k] for k in TITLE_KEYS if k in titles), first), mtime)


def _changed(path: Path) -> float:
    try:
        return path.stat().st_mtime
    except OSError:  # deleted since the look at the folder
        return 0.0


def list_chats(folder: Path, limit: int = 50, projects: Path = PROJECTS) -> list[Chat]:
    """Up to `limit` resumable chats of `folder`, newest first."""
    folder = folder.resolve()  # claude notes where a folder really is, also when a root of projects is a link
    files = sorted(_files(folder, projects), key=_changed, reverse=True)
    chats = []
    for path in files:
        if chat := read_chat(path, folder):
            chats.append(chat)
            if len(chats) == limit:
                break
    return chats
