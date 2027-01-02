"""The window's end of the socket (contracts 28.2), and the one start of the root part: the password is asked once,
and the kind and the answers go in through its standard input, never into an argument or the environment."""
import json
import os
import secrets
import socket
import subprocess
import sys
import time
from pathlib import Path

SOCK = "/run/vpc-setup/sock"
UNIT = "vpc-setup"
PASSWORD = "Without the administrator's password nothing can be installed."
NOT_RUNNING = "The setup does not run."
BUSY = "Another setup is running on this PC."


class Refused(Exception):
    pass


class Remote:
    """The methods of `Setup` that belong to a run."""

    def __init__(self, sock: str = SOCK, patience: float = 10, ticket: str = ""):
        self.sock, self.patience, self.ticket = sock, patience, ticket

    def _ask(self, op: str, **more):
        until = time.monotonic() + self.patience
        while True:
            try:
                with socket.socket(socket.AF_UNIX) as conn:
                    conn.settimeout(60)
                    conn.connect(self.sock)
                    conn.sendall((json.dumps({"op": op, **more}) + "\n").encode())
                    with conn.makefile("rb") as lines:
                        answer = json.loads(lines.readline(8 << 20) or b"null")
                break
            except PermissionError:                             # the run of another user of this PC
                raise Refused(BUSY) from None
            except (FileNotFoundError, ConnectionRefusedError):
                if time.monotonic() >= until:
                    raise Refused(NOT_RUNNING) from None
                time.sleep(0.2)
            except (ConnectionResetError, BrokenPipeError):   # closed without an answer
                answer = None
                break
        if not answer:
            raise Refused("Only the user who started the setup may ask it.")
        if not answer.get("ok"):
            raise Refused(answer.get("msg") or "The setup said no.")
        return answer.get("data")

    def state(self) -> dict:
        return self._ask("state")

    def progress(self, after: int = 0, wait: float = 0) -> dict:
        return self._ask("progress", after=after, wait=wait)

    def stop(self) -> None:
        self._ask("stop")

    def tests(self) -> dict:
        return self._ask("tests")

    def retest(self, id: str) -> dict:
        return self._ask("retest", id=id)

    def pair(self) -> dict:
        return self._ask("pair")

    def log(self) -> str:
        return self._ask("log")

    def secret(self, id: str, value: str) -> None:
        self._ask("secret", id=id, value=value, ticket=self.ticket)

    def end(self) -> None:
        self._ask("end")


def asker(env, terminal: bool, root: bool) -> list[str]:
    """What asks for the password."""
    if root:
        return []
    if env.get("SUDO_ASKPASS"):
        return ["sudo", "-A"]
    return ["sudo"] if terminal else ["pkexec"]


def asking() -> list[str]:
    return asker(os.environ, sys.stdin is not None and sys.stdin.isatty(), os.geteuid() == 0)


def command(ask: list[str], program: Path) -> list[str]:
    return [*ask, "systemd-run", "--collect", "--pipe", "--quiet", f"--unit={UNIT}", "-p", "TimeoutStopSec=600",
            "/usr/bin/python3", "-I", "-B", str(program)]


def _make_room(sock: str, run) -> None:
    """The unit of a run that has ended goes on serving its window for 30 minutes, and its name is free only once it
    has gone; without this the next choice would fail as if the password had been wrong."""
    if not Path(sock).exists():
        return
    old = Remote(sock, patience=0)
    try:
        running = old.state()["at"] == "running"
    except Refused as error:
        if str(error) == NOT_RUNNING:               # a socket that nobody listens at
            return
        raise
    if running:
        raise Refused(BUSY)
    old.end()
    until = time.monotonic() + 10
    show = ["systemctl", "show", "-p", "LoadState", "--value", f"{UNIT}.service"]
    while run.run(show, capture_output=True, text=True).stdout.strip() == "loaded" and time.monotonic() < until:
        time.sleep(0.1)


def launch(kind: str, user: str, answers: dict, front: dict | None, staging: bool, purge: bool,
           run=subprocess, sock: str = SOCK) -> Remote:
    """Starts the run and answers its Remote. The unit goes on when this program ends."""
    _make_room(sock, run)
    ticket = secrets.token_hex(32)          # who has it may hand the run a secret: this window and nobody else (8)
    line = json.dumps({"kind": kind, "user": user, "answers": answers, "front": front, "staging": staging,
                       "purge": purge, "ticket": ticket}) + "\n"
    ask = asking()
    try:
        proc = run.Popen(command(ask, Path(__file__).with_name("rootpart.py")), stdin=subprocess.PIPE,
                         stdout=subprocess.PIPE, text=True)
        proc.stdin.write(line)
        proc.stdin.close()
        answer = proc.stdout.readline()
    except OSError:
        raise Refused(PASSWORD) from None
    try:
        told = json.loads(answer)
    except ValueError:                          # no line at all: the password was wrong or the window was closed
        raise Refused(PASSWORD) from None
    if not told.get("ok"):
        raise Refused(told.get("msg") or "The setup said no.")
    return Remote(sock, ticket=ticket)
