"""Switch the Claude account this PC's claude uses (`claude auth login`), driven from Telegram.

The login runs in its own tmux pane on the bot's socket, session `auth-login`: not `rc-*`, so it is never listed
as a project session nor stopped by stop_all. claude prints a sign-in link whose page (claude.com: email → the
code Claude emails → Authorize) ends by showing an authentication code; the code typed into Telegram is pasted
at claude's `Paste code here if prompted >`. The old login stays in place until the new one succeeds.
"""
from __future__ import annotations

import asyncio
import json
import re
import shlex
from pathlib import Path
from urllib.parse import parse_qs, urlsplit

import sessions

NAME = "auth-login"
CLAUDE = "claude"
WAITS = 3600   # seconds until a login that nobody finishes ends: he may just leave the page, and nothing says so here
CONFIG = Path.home() / ".claude.json"
LINK_RE = re.compile(r"https://\S+/oauth/authorize\?\S+")
EMAIL_RE = re.compile(r"[^@\s]+@[^@\s]+\.[^@\s]+")
# the callback page shows <code>#<state>, both base64url (claude splits on '#'); anything else is refused, so a
# project name typed into a stale code step never reaches claude's prompt
CODE_RE = re.compile(r"(?=.{20,1024}$)[A-Za-z0-9._~-]+#[A-Za-z0-9._~#-]+")


LOGGED_OUT = "nobody (logged out)"


def current(config: Path = CONFIG) -> str:
    """'email (plan)' claude is logged in as, from ~/.claude.json oauthAccount."""
    try:
        a = json.loads(config.read_text()).get("oauthAccount") or {}
    except FileNotFoundError:  # claude never ran on this PC
        return LOGGED_OUT
    except (OSError, ValueError):  # mid-write by a running claude
        return "unknown (could not read ~/.claude.json)"
    email = a.get("emailAddress") or LOGGED_OUT
    return f"{email} ({a['planDisplayName']})" if a.get("planDisplayName") else email


async def start(email: str) -> str | None:
    """Start `claude auth login --email <email>`, replacing any unfinished one (its link dies with it).
    The sign-in link, or None if claude printed none (its screen: sessions.tail(NAME))."""
    await sessions.end(NAME)
    # BROWSER=true: no sign-in tab pops up on the office desktop; `&&`: on success the pane ends with the new account;
    # --foreground: else it could not read the code from the terminal
    script = (f"BROWSER=true timeout --foreground -k 5 {WAITS} {CLAUDE} auth login --email {shlex.quote(email)}"
              f" && {CLAUDE} auth status --text")
    cmd = sessions.in_login_shell(["sh", "-c", script])
    code, out = await sessions._tmux("new-session", "-d", "-s", NAME, "-c", str(Path.home()) + "/",
                                     shlex.join(cmd), ";", "set-option", "-t", NAME, "remain-on-exit", "on")
    if code:
        raise RuntimeError(out.strip() or f"tmux exited {code}")
    return await sessions.wait_for_url(NAME, 30, LINK_RE)


async def screen(lines: int = 12) -> str:
    """The login pane's last lines, minus the ~600-char sign-in link."""
    return "\n".join(ln for ln in (await sessions.tail(NAME, lines)).splitlines() if not LINK_RE.search(ln))


def state_of(link: str) -> str:
    """The `state` of a sign-in link, which tells one login from another. "": it has none."""
    return parse_qs(urlsplit(link).query).get("state", [""])[0]


def outdated(code: str, seen: str | None, shown: str) -> bool:
    """Whether `code` would only end a newer login. Both have to be so: another login waits on the screen than the one that its
    sender had `seen` (its state_of), and what stands behind the # is not the state of the one that waits. A state that merely
    differs proves nothing, because nobody has seen yet that claude's page gives it back: claude itself judges such a code.
    A link that the screen has cut off counts by what is left of it."""
    links, mark = LINK_RE.findall(shown), code.partition("#")[2]
    waits = state_of(links[-1]) if links else ""
    if not (seen and waits and mark) or waits.startswith(seen) or seen.startswith(waits):
        return False
    return not mark.startswith(waits)


async def submit(code: str, seen: str | None = None, timeout: float = 30.0) -> str:
    """Paste `code` into the waiting login: "ok" (logged in), "failed" (claude exited with an error),
    "pending" (still running: claude asked again, or is slow) or "gone" (no login waiting, or a newer one took
    its place, in the chat or in the app). `seen`: the state of the login that the sender has begun."""
    rc, dead = await sessions._tmux("display-message", "-p", "-t", f"={NAME}:", "#{pane_dead}")
    if rc or dead.strip() == "1" or outdated(code, seen, await sessions.output(NAME)):
        return "gone"
    await sessions._tmux("send-keys", "-t", f"={NAME}:", "-l", "--", code)  # -l: typed as text, never key names
    await sessions._tmux("send-keys", "-t", f"={NAME}:", "Enter")
    for _ in range(int(timeout * 2)):
        await asyncio.sleep(0.5)
        rc, out = await sessions._tmux("display-message", "-p", "-t", f"={NAME}:",
                                       "#{pane_dead} #{pane_dead_status}")
        dead, _, status = out.strip().partition(" ")
        if rc:
            return "gone"
        if dead == "1":
            return "ok" if status == "0" else "failed"
    return "pending"
