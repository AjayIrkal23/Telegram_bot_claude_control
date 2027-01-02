"""The calls of the user (contracts 30.4). The root part runs this file with `runuser`, with one line of JSON on its
standard input, and reads one line back; so nothing is written into his home by root."""
import ast
import hashlib
import json
import os
import subprocess
import sys
import tempfile
import time
from pathlib import Path

if __package__ in (None, ""):               # started as a file: from the source tree, the package or /opt/vpc
    _here = Path(__file__).resolve().parent
    for _top in (_here.parent.parent, _here.parent / "opt", _here.parent):
        if (_top / "vpc" / "common").is_dir() or _top == _here.parent:
            sys.path.insert(0, str(_top))
    __package__ = _here.name
    __import__(__package__)

from . import botcheck, fileops  # noqa: E402

EXTENSIONS = ".local/share/gnome-shell/extensions/"


class User:
    def __init__(self, given: dict, run=subprocess.run, sleep=time.sleep, clock=time.monotonic):
        self.root, self.home = Path(given.get("root", "/")), given["home"]
        self.run, self.sleep, self.clock = run, sleep, clock

    def path(self, path: str) -> Path:
        return self.root / path.lstrip("/")

    def sh(self, argv: list, timeout: float | None = 60, check: bool = False):
        done = self.run(argv, capture_output=True, text=True, errors="replace", timeout=timeout, check=False)
        if check and done.returncode:
            said = (done.stderr or done.stdout or "").strip().splitlines()
            raise RuntimeError(f"{os.path.basename(argv[0])}: {said[-1] if said else done.returncode}")
        return done

    def bot_env(self) -> tuple[str, int]:
        """Token and owner of the bot of this PC; ("", 0) without one."""
        values = fileops.env_read(self.path(f"{self.home}/.config/claude-rc-bot/bot.env"))
        owner = values.get("ALLOWED_USER_IDS", "").split(",")[0].strip()
        return values.get("TELEGRAM_BOT_TOKEN", "").strip("\"'"), int(owner) if owner.isdigit() else 0


def folder(u: User, a: dict) -> None:
    fileops.folder(u.path(a["path"]), a["mode"])


def write(u: User, a: dict) -> None:
    fileops.write(u.path(a["path"]), a["text"].encode(), a["mode"])


def tree(u: User, a: dict) -> None:
    fileops.copy_tree(u.path(a["from"]), u.path(a["to"]))


def swap(u: User, a: dict) -> str:
    if a.get("with") == "before":
        return fileops.swap_before(u.path(a["path"]), a["old"])
    return fileops.swap(u.path(a["path"]), a["old"], a.get("pair"))


def swap_back(u: User, a: dict) -> None:
    how = a.get("how") or ("swapped" if a.get("with") == "before" else None)
    fileops.swap_back(u.path(a["path"]), how, a["old"])


def settings(u: User, a: dict) -> None:
    source = u.path(a["from"]) if a.get("from") else None
    set_, add = dict(a["set"]), dict(a["add"])
    if a.get("claude_from"):                    # agent.json names the same command for claude as the bot's .env
        told = fileops.env_read(u.path(a["claude_from"])).get("CLAUDE_CMD")
        for part in (set_, add):
            if told and "bot" in part:
                part["bot"] = part["bot"] | {"claude_cmd": told}
    fileops.settings(u.path(a["path"]), a["mode"], set_, add, source, a.get("only"),
                     tuple(a.get("drop") or ()), a.get("also"))


def gone(u: User, a: dict) -> None:
    path = u.path(a["path"])
    if not a.get("empty"):
        fileops.gone(path)
    elif path.is_dir() and not any(path.iterdir()):     # what somebody put into our folder is his: it stays
        path.rmdir()


def snapshot(u: User, a: dict) -> dict:
    return fileops.snapshot(u.path(a["path"]), bool(a.get("tree")))


def put_back(u: User, a: dict) -> None:
    if a.get("was") is None:
        return
    fileops.restore(u.path(a["path"]), a["was"])
    if "/.config/systemd/user/" in a["path"]:
        u.sh(["systemctl", "--user", "daemon-reload"])


def venv(u: User, a: dict) -> None:
    """Ubuntu's own Python, wheels only and every one with its sum, so no compiler is needed."""
    path = u.path(a["path"])
    fileops.gone(path)                                  # one that a cut left half made
    u.sh(["/usr/bin/python3", "-m", "venv", str(path)], timeout=None, check=True)
    u.sh([str(path / "bin/pip"), "install", "--require-hashes", "--only-binary", ":all:", "--no-input",
          "--disable-pip-version-check", "-r", str(u.path(a["requirements"]))], timeout=None, check=True)


def user_unit(u: User, a: dict) -> None:
    with tempfile.TemporaryDirectory() as scratch:
        Path(scratch, a["name"]).write_text(a["text"])
        u.sh(["systemd-analyze", "--user", "verify", f"{scratch}/{a['name']}"], check=True)
    fileops.write(u.path(f"{u.home}/.config/systemd/user/{a['name']}"), a["text"].encode(), 0o644)
    u.sh(["systemctl", "--user", "daemon-reload"], check=True)


def user_service(u: User, a: dict) -> None:
    if a["do"] == "daemon-reload":
        u.sh(["systemctl", "--user", "daemon-reload"], check=True)
    elif a["do"] != "none":
        u.sh(["systemctl", "--user", a["do"], a["name"]], timeout=130, check=a["do"] not in ("stop", "disable"))


def extension(u: User, a: dict) -> None:
    """GNOME loads it at the next login."""
    to = u.path(f"{u.home}/{EXTENSIONS}{a['name']}")
    key = ["gsettings", "get", "org.gnome.shell", "enabled-extensions"]
    told = u.sh(key, check=True).stdout.strip().removeprefix("@as ")
    names = [name for name in ast.literal_eval(told or "[]") if name != a["name"]]
    if a["on"]:
        fileops.copy_tree(u.path(a["from"]), to)
        names.append(a["name"])
    else:
        fileops.gone(to)
    u.sh(["gsettings", "set", "org.gnome.shell", "enabled-extensions", str(names)], check=True)


def dress(u: User, a: dict) -> None:
    """What a program may set at Telegram (28.4)."""
    token, owner = u.bot_env()
    if token and owner:
        from . import telegram
        picture = None if a.get("off") else Path(__file__).with_name("logo.jpg")
        telegram.dress(token, owner, a.get("host"), picture)


def board(u: User, a: dict) -> None:
    """Takes the entry of this PC off the list of the bot; the bot itself writes it (26.5)."""
    token, owner = u.bot_env()
    if not a["on"] and token and owner:
        from . import telegram
        machine = u.path("/etc/machine-id").read_text().strip()
        telegram.forget(token, owner, hashlib.sha256(f"vpc pc{machine}".encode()).hexdigest()[:8])


def note(u: User, a: dict) -> None:
    from book import Book
    Book(u.path(f"{u.home}/.local/state/claude-rc-bot/book.sqlite")).note(a["key"], a["value"])


def check(u: User, a: dict) -> dict:
    wanted, seconds = a["id"], 1 if a.get("when") == "before" else a["seconds"]

    def sh(argv):
        return u.sh(argv)

    if wanted in ("root", "agent", "oldbot"):       # the bot of before writes no sign of life, so its process has to stay
        unit = "claude-rc-bot" if wanted == "oldbot" else f"vpc-{wanted}"
        return botcheck.stays(sh, unit, wanted == "agent", seconds, u.sleep)
    if wanted == "bot":
        def reaches() -> bool:
            from . import telegram
            try:
                telegram.me(u.bot_env()[0])
            except Exception:                  # noqa: BLE001 - refused or out of reach: it does not reach him
                return False
            return True
        alive = u.path(f"{u.home}/.local/state/claude-rc-bot/alive.json")
        return botcheck.bot(sh, alive, reaches, seconds, u.sleep, before=a.get("when") == "before")
    from . import verify
    until = u.clock() + seconds
    while True:
        found = verify.one(wanted, a.get("build", ""))
        if found.get("state") == "works" or u.clock() >= until:
            return {"state": found.get("state", "fails"), "why": found.get("why", "")}
        u.sleep(2)


CALLS = {one.__name__: one for one in (
    folder, write, tree, swap, swap_back, settings, gone, snapshot, put_back, venv, user_unit, user_service,
    extension, dress, board, note, check)}


def main() -> int:
    try:
        given = json.loads(sys.stdin.readline())
        answer = {"ok": CALLS[given["name"]](User(given), given["args"])}
    except Exception as error:                  # noqa: BLE001 - whatever it is, the run has to say and undo it
        answer = {"error": str(error) or type(error).__name__}
    print(json.dumps(answer))
    return 0


if __name__ == "__main__":
    sys.exit(main())
