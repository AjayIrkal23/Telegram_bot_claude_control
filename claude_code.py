"""What the bot knows about Claude Code itself: what its pane shows and asks, and the file in which it notes a trusted folder."""
from __future__ import annotations

import asyncio
import json
import os
import re
import tempfile
import time
from pathlib import Path

URL_RE = re.compile(r"https://claude\.ai/code\S*")
# a resumed chat first redraws its history (which may quote claude.ai/code links): only the status line counts
RC_URL_RE = re.compile(r"remote-control is active.*?(https://claude\.ai/code/\S+)")
RC_WINDOW_RE = re.compile(r"available in the Claude mobile app and at (https://claude\.ai/code/\S+)")
# claude ≥2.1.294 remote-control in an untrusted folder waits here (older versions exited "Workspace not trusted")
TRUST_PROMPT_RE = re.compile(r"^Trust .+\? \[y/N\]\s*$")
# claude ≥2.1.33x: resuming a chat started under another login stops at two pickers before it starts:
# "This session belongs to another account" (Exit / Change login / Copy to <current login> and continue),
# then "Copy this session to <login>?" (Continue / ❯ Go Back). Title → the option the bot picks: the copy
# runs on the current login, the original stays with the account that started it.
PICKERS = (("This session belongs to another account", lambda opt: opt.startswith("Copy to ")),
           ("Copy this session to ", lambda opt: opt == "Continue"))
COPY_SETTLES = 8   # polls (4 s) without a link after the copy: older versions show it by themselves


def picker_key(lines: list[str]) -> str | None:
    """The key that moves a known picker (PICKERS) one step to its answer: Up / Down toward it, Enter on
    it. Only when the picker's "enter to confirm" footer (its case changes between versions) is the LAST
    non-blank line (a picker quoted in a redrawn chat never is); the newest title on screen wins; an
    unknown layout gets no key."""
    if not lines or "enter to confirm" not in lines[-1].lower():
        return None
    window = lines[-15:]
    found = [(i, wanted) for i, ln in enumerate(window) for title, wanted in PICKERS if title in ln]
    if not found:
        return None
    top, wanted = found[-1]
    opts = [ln.strip() for ln in window[top + 1:-1]]
    cursor = next((i for i, o in enumerate(opts) if o.startswith("❯")), None)
    target = next((i for i, o in enumerate(opts) if wanted(o.removeprefix("❯").strip())), None)
    if cursor is None or target is None:
        return None
    return "Enter" if cursor == target else "Up" if target < cursor else "Down"


async def wait_for_url(run, pane: str, timeout: float, pattern: re.Pattern) -> str | None:
    """The link that claude prints in the tmux pane `pane` (the last `pattern` match), if it shows up within `timeout` seconds
    (None at once if claude exits or the pane is gone: what a dead one says stays readable). `run`: tmux, as sessions runs it.
    A `Trust <dir>? [y/N]` prompt on the last line is answered y: tapping the folder is the consent (a prompt quoted in a resumed
    chat's history is never the last line). The other-account pickers (PICKERS) are answered one key per poll by picker_key().
    The copy that they make starts without Remote Control (claude 2.1.356 drops the flag), so it is typed once the chat is open."""
    copied: int | None = None   # polls since the last picker; None: there was none, or the command is typed
    typed = False
    for _ in range(int(timeout * 2)):
        _, screen = await run("capture-pane", "-p", "-J", "-t", pane, "-S", "-200")
        if found := pattern.findall(screen):
            return found[-1].rstrip(".,)")
        lines = [ln for ln in screen.splitlines() if ln.strip()]
        if lines and TRUST_PROMPT_RE.match(lines[-1]):
            await run("send-keys", "-t", pane, "y", "Enter")
        if key := picker_key(lines):
            await run("send-keys", "-t", pane, key)
            copied = 0
        elif copied is not None:
            copied += 1
            if copied >= COPY_SETTLES and any(ln.strip() == "❯" for ln in lines[-6:]):  # the empty input line
                await run("send-keys", "-t", pane, "-l", "/remote-control")  # a name behind it is sent as a message
                await asyncio.sleep(0.5)
                await run("send-keys", "-t", pane, "Enter")
                copied, typed = None, True
        if typed and lines and "esc to close" in lines[-1].lower() and (found := RC_WINDOW_RE.findall(screen)):
            await run("send-keys", "-t", pane, "Escape")   # it was on already: a window with the link
            return found[-1].rstrip(".,)")
        code, dead = await run("display-message", "-p", "-t", pane, "#{pane_dead}")
        if code or dead.strip() == "1":
            return None
        await asyncio.sleep(0.5)
    return None


def refuse_unreadable(folder: Path) -> None:
    """Raises for a folder that claude cannot work in: of a name that is not UTF-8 it says that there is no such folder."""
    try:
        str(folder).encode()
    except UnicodeEncodeError:
        name = os.fsencode(folder.name).decode(errors="replace")
        raise RuntimeError(f"Claude cannot start in the folder {name}: its name is not UTF-8.") from None


def trust(folder: Path, config: Path = Path.home() / ".claude.json", retries: int = 5) -> None:
    """Accept Claude's workspace-trust dialog for `folder` — what running `claude` there once does.
    Without projects[<folder>].hasTrustDialogAccepted in ~/.claude.json the resumed TUI opens its trust
    dialog and `claude remote-control` asks `Trust …? [y/N]` (wait_for_url answers that one). No-op if
    already trusted.

    Running claude processes rewrite ~/.claude.json too, so: write atomically (unique tmp + rename), then
    re-read to confirm our key survived; retry if another writer raced us or the file was mid-write.
    ponytail: read-modify-write, a claude save landing in the same few ms is lost; a lock claude honours doesn't exist."""
    refuse_unreadable(folder)
    key, config = str(folder.resolve()), config.resolve()  # claude looks up where the folder really is; a linked config stays a link
    for attempt in range(retries + 1):  # the last pass only verifies
        try:
            data = json.loads(config.read_text()) if config.exists() else {}
        except (json.JSONDecodeError, UnicodeDecodeError):  # half-written by claude, or corrupt: never overwrite it
            time.sleep(0.2 * (attempt + 1))
            continue
        projects = data.setdefault("projects", {}) if isinstance(data, dict) else None
        entry = projects.setdefault(key, {}) if isinstance(projects, dict) else None
        if not isinstance(entry, dict):
            raise RuntimeError(f"{config} is not what claude writes; it was left as it is")
        if entry.get("hasTrustDialogAccepted") is True:
            return
        if attempt == retries:
            break
        entry["hasTrustDialogAccepted"] = True
        mode = config.stat().st_mode & 0o777 if config.exists() else 0o600
        fd, tmp = tempfile.mkstemp(dir=config.parent, prefix=f".{config.name}.rc-bot-", suffix=".tmp")  # 0600
        try:
            with os.fdopen(fd, "w") as f:
                json.dump(data, f, indent=2)
                f.flush()
                os.fsync(f.fileno())    # a power cut must not leave it empty: the login is in it
            os.chmod(tmp, mode)
            os.replace(tmp, config)
        except BaseException:
            Path(tmp).unlink(missing_ok=True)
            raise
        time.sleep(0.1)  # loop re-reads: confirms the key survived any concurrent claude save
    raise RuntimeError(f"could not mark {key} as trusted in {config}")
