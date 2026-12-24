"""The GitHub login of this PC (`gh auth login`), driven from Telegram.

gh prints a one-time code that the owner enters on github.com/login/device, on any device, and waits until he has. It runs in its own tmux pane on
the bot's socket like the Claude login (`account.py`). The token goes into gh's own file (0600) and not into the desktop keyring, which is locked
after a restart until somebody logs in at the screen.

Every PC gets a login of its own. Never copy a token to another PC, and never call `gh auth logout` to start over: since gh 2.107 it revokes the
token on GitHub, so every PC that has a copy is logged out (2026-12-23).
"""
from __future__ import annotations

import asyncio
import os
import re
import shlex
import shutil
from pathlib import Path

import sessions

NAME = "auth-github"
GH = "gh"
WAITS = 960   # seconds until a login that nobody finishes ends: GitHub's code is good for 15 minutes
CODE_RE = re.compile(r"[Oo]ne-time code[^A-Z0-9]*([A-Z0-9]{4}-[A-Z0-9]{4})")


async def user(timeout: float = 5.0) -> str | None:
    """The account gh works with; "" when it has none that GitHub accepts; None when gh or GitHub did not answer."""
    path = f"{Path.home()}/.local/bin:{os.environ.get('PATH', os.defpath)}"
    program = shutil.which(GH, path=path)
    if not program:
        return None
    p = await asyncio.create_subprocess_exec(program, "api", "user", "--jq", ".login", env={"HOME": str(Path.home()), "PATH": path},
                                             stdin=asyncio.subprocess.DEVNULL, stdout=asyncio.subprocess.PIPE, stderr=asyncio.subprocess.PIPE)
    try:
        out, err = await asyncio.wait_for(p.communicate(), timeout)
    except asyncio.TimeoutError:
        return None
    finally:
        if p.returncode is None:
            p.kill()
            await p.wait()
    if p.returncode == 0:
        return out.decode().strip()
    return "" if p.returncode == 4 or b"401" in err or b"gh auth login" in err else None


async def start() -> str | None:
    """Starts a login, replacing one that was not finished, and returns its one-time code. None: gh printed none (see screen())."""
    await sessions.end(NAME)
    scopes = shlex.quote(os.environ.get("GITHUB_SCOPES") or "workflow")  # beside gh's own: repo, read:org, gist
    # without a question at the prompt gh waits for the page at once; setup-git: git over https uses this login
    script = (f"BROWSER=true GH_PROMPT_DISABLED=1 timeout --foreground -k 5 {WAITS}"
              f" {GH} auth login --hostname github.com --git-protocol https --web --insecure-storage --scopes {scopes} < /dev/null && {GH} auth setup-git --hostname github.com")
    code, out = await sessions._tmux("new-session", "-d", "-s", NAME, "-c", f"{Path.home()}/", "-x", "220", "-y", "50",
                                     shlex.join(sessions.in_login_shell(["sh", "-c", script])),
                                     ";", "set-option", "-t", NAME, "remain-on-exit", "on")
    if code:
        raise RuntimeError(out.strip() or f"tmux exited {code}")
    return await sessions.wait_for_url(NAME, 30, CODE_RE)


async def screen(lines: int = 12) -> str:
    return await sessions.tail(NAME, lines)


async def result(code: str, timeout: float = 25.0) -> str:
    """How the login with `code` stands: "ok", "failed", "pending" (nobody has entered it yet) or "gone" (another one took its place)."""
    for _ in range(int(timeout * 2)):
        if code not in await sessions.output(NAME):
            return "gone"
        _, out = await sessions._tmux("display-message", "-p", "-t", f"={NAME}:", "#{pane_dead} #{pane_dead_status}")
        dead, _, status = out.strip().partition(" ")
        if dead == "1":
            return "ok" if status == "0" else "failed"
        await asyncio.sleep(0.5)
    return "pending"
