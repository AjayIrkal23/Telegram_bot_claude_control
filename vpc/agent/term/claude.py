"""A session of Claude as a terminal (contracts 21): `c<key>`, on the bot's own tmux server. It can be looked at and typed
into here; starting and stopping it is the business of the bot's functions."""
import hashlib
import os
import re
import secrets
import shlex
from collections import Counter

import sessions  # the bot's own module: its SOCKET is read at every call

from ...common.protocol import VpcError
from .terminals import title_from
from .tmux import Tmux, state

WIDE = "-x 220 -y 50"                   # the bot reads the link of a session from a screen that is this wide
LOOKED_AT = "@vpc_looked_at"            # stands on a session while the app has its size, new for each viewer
FOR_A_VIEWER = {"status": "off", "prefix": "None", "prefix2": "None", "mouse": "off"}   # while somebody looks
looking: Counter = Counter()            # viewers by session, also those that tmux does not know yet
_ID = re.compile(r"c([0-9a-f]{10})")


def key(name: str) -> str:
    """The same as mark() of the bot's agent.py, which cannot be imported without the bot's settings."""
    return hashlib.sha1(name.encode(errors="surrogateescape")).hexdigest()[:10]


def server() -> Tmux:
    return Tmux("-L", sessions.SOCKET)


async def rows() -> list[dict]:
    found = []
    for pane in await server().panes():
        name, folder = pane["session_name"], pane["@folder"].rstrip("/")
        if name.startswith("rc-"):              # the logins of the bot live there too, and they are nobody's to see
            title = "Home folder" if folder == os.path.expanduser("~") else title_from(folder) if folder else name[3:]
            found.append({"id": f"c{key(name)}", "name": name, "title": title, "root": False,
                          "viewers": int(pane["session_attached"] or 0), **state(pane)})
    return found


async def find(term: str) -> dict:
    if _ID.fullmatch(term):
        for row in await rows():
            if row["id"] == term:
                return row
    raise VpcError("not_found", "That session of Claude is not there any more.")


async def widen_again() -> None:
    """Gives every session that no viewer of the app looks at any more its own settings back, and its width when
    nobody else looks either. Also after the agent was ended while somebody did."""
    tmux = server()
    rc, out, _ = await tmux.run("list-sessions", "-F", f"#{{session_name}}\t#{{{LOOKED_AT}}}")
    for line in out.splitlines() if rc == 0 else ():
        name, _, mark = line.partition("\t")
        if mark and not looking[name]:
            # Who comes from now on puts another mark there. So tmux looks itself, in one step with each change.
            same = f"#{{==:#{{{LOOKED_AT}}},{mark}}}"
            nobody = f"#{{&&:#{{==:#{{session_attached}},0}},{same}}}"
            window = shlex.quote(f"={name}:")
            # at once, also while he sits at it at the PC: without a prefix key he could not leave it there
            back = " ; ".join(f"set-option -u -t {window} {option}" for option in FOR_A_VIEWER)
            await tmux.run("if-shell", "-F", "-t", f"={name}:", same, back, ";",
                           "if-shell", "-F", "-t", f"={name}:", nobody,
                           f"resize-window -t {window} {WIDE} ; set-option -u -t {window} {LOOKED_AT}")


async def make_ready(name: str) -> None:
    """While somebody looks it has his size, and no key is kept by tmux itself."""
    options = [*FOR_A_VIEWER.items(), (LOOKED_AT, secrets.token_hex(4))]
    line = [part for option in options for part in ("set-option", "-t", f"={name}:", *option, ";")]
    await server()(*line, "set-option", "-w", "-t", f"={name}:", "window-size", "latest")
