"""One tmux server: its commands, and what stands in its panes. Every command is a list of arguments, never a shell line."""
import json
import os
import re
import secrets

from ...common.protocol import VpcError
from .. import env

OWN = ("session_name", "@meta", "session_created", "window_activity", "session_activity", "session_attached",
       "pane_dead", "pane_dead_status", "alternate_on", "mouse_any_flag", "pane_pid")
CHOSEN = ("pane_current_command", "pane_current_path", "@folder")       # anybody may have chosen these names
TEXT_MAX = 3_500_000                    # so long a history may be as JSON: it goes in one message
_KEYS = re.compile(r"[\x00-\x08\x0b-\x1f\x7f-\x9f]")                    # what a paste may not type: all but newline, tab


def surroundings() -> dict:
    """For tmux itself. The server keeps what it was started with for good, so it never gets the agent's environment."""
    runtime = f"/run/user/{os.getuid()}"
    return {"HOME": os.path.expanduser("~"), "PATH": "/usr/bin:/bin", "LANG": "C.UTF-8", "TERM": "xterm-256color",
            "XDG_RUNTIME_DIR": runtime, "DBUS_SESSION_BUS_ADDRESS": f"unix:path={runtime}/bus"}


class Tmux:
    def __init__(self, *where: str):
        """where: the arguments that name the server, as "-L", "claude-rc"."""
        # -u: without a UTF-8 locale it would print _ for everything that is not ASCII
        self.argv = ["/usr/bin/tmux", "-u", *where]

    async def run(self, *args: str, stdin: str | None = None) -> tuple[int, str, str]:
        return await env.run([*self.argv, *args], stdin, 20, surroundings())

    async def __call__(self, *args: str, stdin: str | None = None) -> str:
        rc, out, err = await self.run(*args, stdin=stdin)
        if rc:
            raise VpcError("failed", (err.strip().splitlines() or ["The terminal does not answer."])[-1][:200])
        return out

    async def runs(self) -> bool:
        return (await self.run("display-message", "-p", "#{pid}"))[0] == 0

    async def panes(self) -> list[dict]:
        """Every pane; none when the server does not run. tmux prints names of programs and folders as they are, line
        breaks and tabs too. So a mark that nobody can know beforehand stands around them: else a folder could be called
        like the row of another terminal."""
        mark = secrets.token_hex(16)
        line = "\t".join(f"#{{{name}}}" for name in OWN) + "".join(f"{mark}#{{{name}}}" for name in CHOSEN) + mark
        rc, out, _ = await self.run("list-panes", "-a", "-F", line)
        parts = out.split(mark) if rc == 0 else []
        rows = []
        for number in range(0, len(parts) - 1, len(CHOSEN) + 1):
            own = parts[number].removeprefix("\n").split("\t")
            if len(own) == len(OWN):
                rows.append(dict(zip(OWN + CHOSEN, own + parts[number + 1:number + 1 + len(CHOSEN)])))
        return rows

    async def history(self, name: str, lines: int) -> str:
        """What has scrolled away and the present screen, without colours."""
        out = await self("capture-pane", "-p", "-J", "-t", f"={name}:", "-S", f"-{lines}")
        text = "\n".join(line.rstrip(" ") for line in out.split("\n")).rstrip("\n")
        if len(json.dumps(text)) > TEXT_MAX:                            # the newest counts, from a whole line on
            text = text[-TEXT_MAX // 6:]
            text = text.partition("\n")[2] or text                      # one line alone may be that long
        return text

    async def paste(self, name: str, text: str) -> None:
        """As one paste, so that a program that knows pastes runs nothing by itself. Without control characters: a text
        from anywhere may hold keys, and the end of a paste, too."""
        text = _KEYS.sub("", text.replace("\r\n", "\n").replace("\r", "\n"))
        if text:
            buffer = f"vpc-{secrets.token_hex(4)}"
            await self("load-buffer", "-b", buffer, "-", stdin=text)
            await self("paste-buffer", "-d", "-p", "-b", buffer, "-t", f"={name}:")


def state(pane: dict) -> dict:
    """What the page needs to know of a pane at every moment (contracts 13)."""
    dead, status = pane["pane_dead"] == "1", pane["pane_dead_status"]
    return {"alternate_on": pane["alternate_on"] == "1", "mouse": pane["mouse_any_flag"] == "1",
            "command": pane["pane_current_command"], "folder": pane["pane_current_path"], "dead": dead,
            "status": int(status) if dead and status.isdigit() else None}
