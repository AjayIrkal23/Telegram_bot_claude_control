"""One setup window at a time (contracts 28.5). A second start finds the first through a socket in the runtime folder of
the user: the same person gets a new key and the page again, somebody else at the same login is told, and a program of
another build that only waits is ended."""
import json
import os
import socket
import threading
from pathlib import Path

NAME = "vpc-setup-window.sock"
SOMEBODY = "Someone else is setting up this PC."


def origin(env=os.environ) -> str:
    """From where he sits: the screen, or the machine of an ssh connection."""
    if env.get("SSH_CONNECTION"):
        return "ssh " + env["SSH_CONNECTION"].split()[0]
    return env.get("WAYLAND_DISPLAY") or env.get("DISPLAY") or "terminal"


def path(env=os.environ) -> Path:
    return Path(env.get("XDG_RUNTIME_DIR") or f"/run/user/{os.getuid()}") / NAME


def find(build: str, at: Path | None = None, seat: str | None = None) -> dict | None:
    """What the window that is there says: {"url"} | {"refused"}; None when there is none, or it has just left."""
    try:
        with socket.socket(socket.AF_UNIX) as conn:
            conn.settimeout(10)
            conn.connect(str(at or path()))
            conn.sendall((json.dumps({"build": build, "origin": seat or origin()}) + "\n").encode())
            with conn.makefile("rb") as lines:
                return json.loads(lines.readline(4096) or b"null")
    except (OSError, ValueError):
        return None


class Door:
    """The first window's end. `answer(build, origin)` says what the other one is told."""

    def __init__(self, answer, at: Path | None = None):
        self.answer, self.path = answer, at or path()
        self.socket: socket.socket | None = None

    def open(self) -> bool:
        """False when there is no runtime folder: then a second start does not find this one."""
        try:
            self.path.unlink(missing_ok=True)
            self.socket = socket.socket(socket.AF_UNIX)
            self.socket.bind(str(self.path))
            os.chmod(self.path, 0o600)
            self.socket.listen(4)
        except OSError:
            self.close()
            return False
        threading.Thread(target=self._serve, daemon=True).start()
        return True

    def _serve(self) -> None:
        listening = self.socket
        while True:
            try:
                conn, _ = listening.accept()
            except OSError:
                return
            with conn:
                try:
                    conn.settimeout(5)
                    with conn.makefile("rb") as lines:
                        asked = json.loads(lines.readline(4096))
                    said = self.answer(str(asked["build"]), str(asked["origin"]))
                    conn.sendall((json.dumps(said) + "\n").encode())
                except (OSError, ValueError, KeyError, TypeError):
                    pass

    def close(self) -> None:
        if self.socket:
            try:
                self.socket.shutdown(socket.SHUT_RDWR)
            except OSError:
                pass
            self.socket.close()
            self.socket = None
            self.path.unlink(missing_ok=True)
