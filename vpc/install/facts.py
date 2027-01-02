"""What this PC is (contracts 28.2). Read as the user before any password, and again by the root part; it reads only
what that user may read, and asks state.json for the rest. No value of it is a secret."""
import dataclasses
import json
import os
import platform
import pwd
import re
import subprocess
from pathlib import Path

from vpc.common import pcs

from . import state
from .facts_bot import installed_answers, noted, off_at, others_on_bot, pc_id, running_bot, unit_state
from .steps.want import OWN_FOLDERS

SUPPORTED = {"22.04": "jammy", "24.04": "noble", "26.04": "resolute", "26.10": "stonking"}
NEEDED_MB = 2048
BROWSERS = ("usr/bin/google-chrome", "usr/bin/chromium", "usr/bin/chromium-browser", "snap/bin/chromium")
SHELL_ASKS = "; ".join(f"printf '{key}=%s\\n' \"$({what})\"" for key, what in (
    ("claude", "command -v claude"), ("gh", "command -v gh"), ("git_name", "git config --global user.name"),
    ("git_email", "git config --global user.email")))


def _out(run, argv: list, timeout: float = 10, always: bool = False) -> str:
    """What a program says, "" when it is not there, says no or takes too long. `always`: whatever its exit code."""
    try:
        done = run(argv, capture_output=True, text=True, errors="replace", timeout=timeout, check=False)
    except (OSError, subprocess.SubprocessError):
        return ""
    return done.stdout.strip() if always or done.returncode == 0 else ""


def _bot_state(run) -> dict:
    return unit_state(lambda word: _out(run, ["systemctl", f"is-{word}", "claude-rc-bot"], always=True))


def _services(run, user: str, uid: int) -> dict:
    """The two services of the app as they are now, for a way back: off only where systemd says so."""
    as_him = ["runuser", "-u", user, "--", "env", f"XDG_RUNTIME_DIR=/run/user/{uid}"] \
        if os.getuid() == 0 and uid != 0 else []
    found = {}
    for name, ask in (("vpc-root", ["systemctl"]), ("vpc-agent", [*as_him, "systemctl", "--user"])):
        said = {word: _out(run, [*ask, f"is-{word}", name], always=True) for word in ("enabled", "active")}
        found[name] = {"enabled": said["enabled"] != "disabled", "active": said["active"] not in ("inactive", "failed")}
    return found


def _pairs(text: str) -> dict:
    return {key: value.strip().strip("\"'") for key, _, value in
            (line.partition("=") for line in text.splitlines()) if _}


def _read(path: Path) -> str:
    try:
        return path.read_text("utf-8", "replace")
    except OSError:
        return ""


def _who(root: Path) -> tuple[str, int, int, str, str]:
    """(name, uid, gid, home, shell) of him whose PC is set up: as root it is the one of setup.json, else of sudo."""
    if os.getuid() == 0:
        found = re.search(r'"user"\s*:\s*"([^"]+)"', _read(root / "etc/vpc/setup.json"))
        name = found[1] if found else os.environ.get("SUDO_USER") or "root"
        entry = pwd.getpwnam(name)
    else:
        entry = pwd.getpwuid(os.getuid())
    return entry.pw_name, entry.pw_uid, entry.pw_gid, entry.pw_dir, entry.pw_shell or "/bin/sh"


def _desktop(root: Path, run) -> tuple[str, str | None]:
    if (root / "usr/bin/gnome-shell").exists():
        version = re.search(r"(\d+)\.?", _out(run, ["gnome-shell", "--version"]))
        return "gnome", version[1] if version else None
    others = any(any((root / "usr/share" / kind).glob("*.desktop")) for kind in ("xsessions", "wayland-sessions")
                 if (root / "usr/share" / kind).is_dir())
    return "other" if others else "none", None


def _sessions(run, uid: int) -> tuple[str, int]:
    """(kind of his graphical session, open sessions of other people)."""
    kind, others, ranked = "none", 0, []
    for line in _out(run, ["loginctl", "list-sessions", "--no-legend"]).splitlines():
        parts = line.split()
        if len(parts) < 2 or not parts[1].isdigit():
            continue
        told = _pairs(_out(run, ["loginctl", "show-session", parts[0], "-p", "Type", "-p", "State", "-p", "Class"]))
        if told.get("Class", "user") != "user":
            continue
        if int(parts[1]) != uid:
            others += 1
        elif told.get("Type") in ("x11", "wayland") and told.get("State") != "closing":
            ranked.append((told.get("State") != "active", told["Type"]))
    if ranked:
        kind = sorted(ranked)[0][1]
    return kind, others


def _people(root: Path, uid: int) -> list[str]:
    """Other accounts of this PC that somebody can sign in to."""
    found = []
    for line in _read(root / "etc/passwd").splitlines():
        parts = line.split(":")
        if len(parts) == 7 and parts[2].isdigit() and 1000 <= int(parts[2]) < 60000 and int(parts[2]) != uid \
                and not parts[6].endswith(("nologin", "false")):
            found.append(parts[0])
    return found


def _wake(root: Path, run) -> str | None:
    """The port with a cable that carries the default route."""
    found = re.search(r"\bdev (\S+)", _out(run, ["ip", "-o", "route", "show", "default"]))
    port = root / "sys/class/net" / found[1] if found else None
    if not port or (port / "wireless").exists() or _read(port / "type").strip() != "1":
        return None
    return _read(port / "address").strip() or None


def _shell(run, user: str, uid: int, home: str, shell: str, root: Path) -> dict:
    """claude, gh and git as his login shell finds them, because PATH of this program is another one."""
    ask = [shell, "-lc", SHELL_ASKS]
    if os.getuid() == 0 and uid != 0:
        ask = ["runuser", "-u", user, "--", "env", f"HOME={home}", *ask]
    told = _pairs(_out(run, ask, 20))
    usual = root / home.lstrip("/") / ".local/bin/claude"
    name, email = told.get("git_name"), told.get("git_email")
    return {"claude": told.get("claude") or (f"{home}/.local/bin/claude" if usual.exists() else None),
            "gh": told.get("gh") or None, "git": {"name": name, "email": email or ""} if name else None}


def _installed(root: Path, home: str) -> dict | None:
    try:
        setup = json.loads((root / "etc/vpc/setup.json").read_text("utf-8"))
        build, form = setup.get("build"), setup.get("form")
    except (OSError, ValueError, AttributeError):
        return None
    try:
        host = json.loads((root / home.lstrip("/") / ".config/vpc/agent.json").read_text("utf-8")).get("host")
    except (OSError, ValueError, AttributeError):
        host = None
    return {"build": build, "form": form, "state": setup.get("state"), "name": setup.get("name"), "host": host,
            "user": setup.get("user"), "staging": bool(setup.get("staging")), "at": setup.get("at"),
            "bot_back": bool(setup.get("bot_back")), "old_bot_was": setup.get("old_bot_was")}


def _peers(root: Path, name: str) -> dict:
    """{host: entry} of the PCs that are joined with this one, from the list that everybody may read (27.1); the root
    part takes its own, fuller file instead."""
    pcs.use({"pcs": str(root / "etc/vpc/pcs.json"), "pc": name})
    try:
        return {one.host: dataclasses.asdict(one) for one in pcs.peers()}
    finally:
        pcs.use(None)


def _mode(folder: Path) -> int | None:
    return folder.stat().st_mode & 0o7777 if folder.is_dir() else None


def facts(root: Path = Path("/"), run=subprocess.run) -> dict:
    root = Path(root)
    system = _pairs(_read(root / "etc/os-release"))
    name, uid, gid, home, shell = _who(root)
    at_home = root / home.lstrip("/")
    groups = set(_out(run, ["id", "-nG", name]).split())
    desktop, gnome = _desktop(root, run)
    session, other_sessions = _sessions(run, uid)
    machine = {"x86_64": "amd64", "aarch64": "arm64"}.get(platform.machine(), platform.machine())
    try:
        space = os.statvfs(root)
        free = space.f_bavail * space.f_frsize >> 20
    except OSError:
        free = 0
    kept_state = state.read_state(root) or {}
    installed = _installed(root, home)
    bot, says = running_bot(root, home)
    found = {
        "ubuntu": system.get("VERSION_ID") if system.get("ID") == "ubuntu" else None,
        "codename": system.get("VERSION_CODENAME"), "system": system.get("PRETTY_NAME") or "another system",
        "arch": _out(run, ["dpkg", "--print-architecture"]) or machine,
        "python": _out(run, ["/usr/bin/python3", "-c", "import sys;print('%d.%d'%sys.version_info[:2])"]) or None,
        "systemd": (root / "run/systemd/system").is_dir(), "desktop": desktop, "gnome": gnome, "session": session,
        "user": name, "uid": uid, "home": home, "hostname": _read(root / "etc/hostname").strip(),
        "sudo": uid == 0 or bool(groups & {"sudo", "admin", "wheel"}),
        "sudo_free": os.getuid() != 0 and _out(run, ["sudo", "-n", "echo", "yes"]) == "yes",
        "others": {"users": _people(root, uid), "sessions": other_sessions},
        "installed": installed, "bot": bot, "bot_says": says,
        "chrome": any((root / one).exists() for one in BROWSERS), "linger": (root / "var/lib/systemd/linger" / name).exists(),
        **_shell(run, name, uid, home, shell, root),
        "clock": _out(run, ["timedatectl", "show", "-p", "NTPSynchronized", "--value"]) == "yes",
        "ipmi": (root / "dev/ipmi0").exists(), "wake": _wake(root, run),
        "network_manager": _out(run, ["systemctl", "is-active", "NetworkManager"]) == "active",
        "dpkg_broken": bool(_out(run, ["dpkg", "--audit"])), "free_mb": free,
        "kept": kept_state.get("kept"),
        "run": {key: kept_state.get(key) for key in ("kind", "step", "of", "say", "state", "direction", "user")}
        if state.is_broken(root, kept_state) else None,
        "packages": [str(one) for one in kept_state.get("packages") or []],
        "folders": [f"{home}/{one}" for one in ("CODE_FILES", "Projects", "Documents") if (at_home / one).is_dir()],
        "folders_missing": [one for one in OWN_FOLDERS if not (at_home / one).is_dir()],
        "settings_mode": _mode(at_home / ".config/claude-rc-bot"),   # the setup closes it; a removal gives it back
        "before_unit": (root / state.FOLDER / "before").is_dir(), "pc_id": pc_id(root),
        "answers": None, "others_on_bot": False,
    }
    if installed:
        found["answers"] = installed_answers(root, home, says)
        found["others_on_bot"] = others_on_bot(root, home)
        found["off_at"] = off_at(root, home)
        found["peers"] = _peers(root, installed["name"] or "-")
        if installed["form"] == "app":
            found["services_now"] = _services(run, name, uid)
    # the bot of before (28.6): the way back of a run gives it what it has now; how the first setup found it is kept
    # for a removal and `--bot-back`
    if bot and not bot["folder"].startswith("/opt/vpc"):
        found["old_bot_now"] = _bot_state(run)
        if not (installed or {}).get("old_bot_was"):
            found["old_bot_was"] = noted(kept_state, found["old_bot_now"]) or found["old_bot_now"]
    elif bot:           # ours: a way back leaves it switched off when he had switched it off
        found["our_bot_now"] = _bot_state(run)
    return found


def refusal_of_root(root: Path = Path("/"), env=os.environ) -> str | None:
    """Started as root, the program has to know whose PC this is (contracts 28.2)."""
    if re.search(r'"user"\s*:\s*"[^"]+"', _read(root / "etc/vpc/setup.json")) or env.get("SUDO_USER", "root") != "root":
        return None
    return "Start it as your own user: docketrun-assist-setup"


def refusal(found: dict) -> str | None:
    """Why this PC cannot be set up, as the sentence for him (adding-a-pc.md 3.1)."""
    if found["ubuntu"] not in SUPPORTED or found["arch"] != "amd64" or not found["systemd"]:
        what = found["system"] + ("" if found["arch"] == "amd64" else f" on {found['arch']}") \
            + ("" if found["systemd"] else " without systemd")
        return ("This works on Ubuntu 22.04, 24.04, 26.04 and 26.10 with 64-bit Intel or AMD processors. "
                f"This PC has {what}. Nothing was changed.")
    owner = (found["installed"] or {}).get("user")
    if owner and owner != found["user"]:
        return f"Docketrun Assist on this PC belongs to {owner}."
    if found["uid"] == 0:
        return "Start it as your own user: docketrun-assist-setup"
    if not found["sudo"]:
        return "You need an administrator's password on this PC. Sign in as an administrator and start again."
    if found["free_mb"] < NEEDED_MB and not found["installed"]:
        return f"2 GB have to be free on /. There are {found['free_mb']} MB."
    return None
