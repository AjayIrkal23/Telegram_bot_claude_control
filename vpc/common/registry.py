"""The one list of what the app can do (contracts 10): every action, the level of every topic, every page."""
import copy
import importlib
import os
import pkgutil
import re
from functools import lru_cache

from . import actions
from .protect import shared_pcs, system_of
from .protocol import unb64u

TOPICS = {"live": "L", "slow": "L", "identity": "L", "procs": "L", "services": "U", "timers": "U", "journal": "U",
          "containers": "U", "container_logs": "U", "pm2": "U", "updates": "L", "sessions": "L", "users": "U",
          "net": "L", "wifi": "L", "net_saved": "L", "netuse": "U", "speed": "L", "bt": "L", "sound": "L", "talk": "L",
          "media": "L", "printers": "L", "cameras": "L", "drives": "L", "displays": "L", "apps": "U",
          "windows": "U", "guard": "L", "terms": "U", "monitors": "U", "devices": "U", "jobs": "U", "claude": "U",
          "claude_session": "U", "transfers": "U", "code_files": "U", "git": "U", "pcs": "U"}
# what a browser that only signed in with the password may do besides watching level L (contracts 25.4): a new action is
# refused until somebody puts it here
LOOK_ONLY = frozenset({"net.history", "speed.history", "push.get", "auth.lock", "auth.signout"})
CRYPTTAB, DRACUT = "/etc/crypttab", "/usr/bin/dracut"
PAGES = ("overview", "screen", "terminal", "files",
         "wifi", "cable", "addresses", "vpn", "hotspot", "proxy", "firewall", "ports", "usage", "speed",
         "bluetooth", "sound", "media", "printers", "cameras", "drives", "displays", "mouse", "keyboard",
         "power", "processes", "services", "containers", "logs", "updates", "users", "datetime", "region", "about",
         "claude", "appearance", "dock", "multitasking", "notifications", "search", "apps", "windows", "clipboard",
         "accessibility", "privacy", "sharing", "color", "accounts", "guard",
         "paired", "activity", "app", "pcs")
# the pages of the desktop: a PC without GNOME has none of them (contracts 29, 5.1)
DESKTOP_PAGES = ("screen", "displays", "mouse", "keyboard", "appearance", "dock", "multitasking", "notifications",
                 "search", "apps", "windows", "clipboard", "accessibility", "privacy", "sharing", "color", "accounts",
                 "guard")


def merge(lists) -> dict[str, dict]:
    found: dict[str, dict] = {}
    for entries in lists:
        for entry in entries:
            if entry["id"] in found:
                raise ValueError(f"the action {entry['id']} is there twice")
            found[entry["id"]] = entry
    return found


@lru_cache
def load() -> dict[str, dict]:
    """id -> entry. Shared: callers read it and never write into it."""
    names = sorted(module.name for module in pkgutil.iter_modules(actions.__path__))
    return merge(importlib.import_module(f"{actions.__name__}.{name}").ACTIONS for name in names)


def _entry(action_id: str) -> dict:
    if action_id not in load():
        raise ValueError(f"unknown action: {action_id}")
    return load()[action_id]


def level_for(action_id: str, shared: bool) -> str:
    entry = _entry(action_id)
    return entry.get("level_shared", entry["level"]) if shared else entry["level"]


def _by_itself(options: list[str]) -> bool:
    """A disk that the TPM opens. Only dracut reads tpm2-device=: Ubuntu's initramfs-tools ignores it and asks."""
    named = {option.split("=")[0] for option in options}
    return "tpm2-device" in named and "tpm2-pin" not in named and os.path.exists(DRACUT)


def _disk() -> str:
    """For a restart of a PC that asks for a disk password at its own keyboard: a disk without a key file that the TPM
    does not open. noauto and nofail do not say that nobody asks: the initramfs ignores noauto for its disks, and fstab
    may still mount such a disk at the start. Clevis leaves no trace in that file, so such a PC is still warned."""
    try:
        with open(CRYPTTAB, encoding="utf-8", errors="replace") as file:
            rows = [line.split() for line in file]
    except OSError:
        return ""
    asks = any(len(row) > 1 and not row[0].startswith("#") and (len(row) == 2 or row[2] in ("none", "-"))
               and not _by_itself("".join(row[3:4]).split(",")) for row in rows)
    return " It waits for the disk password at its own keyboard. You cannot bring it back from here." if asks else ""


def for_pc(pc: str, shared: bool) -> list[dict]:
    """The entries as `ready` carries them: the levels and texts of this PC. Every D is held and always asks."""
    root = "administrator" if system_of(pc) == "windows" else "root"
    holders = " or ".join(shared_pcs())          # who else reads what goes into the chat
    others = f" Everybody who can log in to {holders} can fetch it too." if holders else ""
    disk = _disk()
    out = []
    for action_id, entry in load().items():
        item = copy.deepcopy(entry)
        item["level"] = level_for(action_id, shared)
        item.pop("level_shared", None)
        if item["level"] == "D":
            item.update(ask="hold", ask_if={})
        for key in ("before", "after"):
            if isinstance(item[key], dict):
                item[key] = item[key].get("shared" if shared else "*", item[key]["*"])
            item[key] = item[key].replace("{root}", root).replace("{others}", others).replace("{disk}", disk)
        out.append(item)
    return out


def _plain_text(name: str, value: object, limit: int) -> str:
    if not isinstance(value, str) or len(value) > limit or "\0" in value:
        raise ValueError(f"{name}: text of at most {limit} characters")
    try:
        value.encode()
    except UnicodeEncodeError:              # half of a character, from JSON; the page shows what stands here
        raise ValueError(f"{name}: this text has a character that cannot be stored") from None
    return value


def _path(name: str, value: str) -> str:
    if not value.startswith("/") or "\0" in value or ".." in value.split("/") or len(os.fsencode(value)) > 4096:
        raise ValueError(f"{name}: an absolute path without '..'")
    return value


def _check(name: str, kind: str, value: object) -> object:
    base, inner = re.fullmatch(r"(\w+)(?:\((.*)\))?", kind).groups()
    if base == "bool" and isinstance(value, bool):
        return value
    if base in ("int", "num") and isinstance(value, (int,) if base == "int" else (int, float)) \
            and not isinstance(value, bool):
        low, high = map(float, inner.split("..")) if inner else (-2.0**63, 2.0**63)
        if low <= value <= high:        # false for nan; exact for a whole number of any size
            return value
    if base == "str":
        return _plain_text(name, value, int(inner or 255))
    if base == "path":
        return _path(name, _plain_text(name, value, 4096))
    if base == "enum":
        options = inner.split("|")
        if all(o.isdigit() for o in options):      # a number choice comes as a number
            if type(value) is int and str(value) in options:
                return value
        elif isinstance(value, str) and value in options:
            return value
    if base == "list":
        of, limit = inner.split(",")
        if isinstance(value, list) and len(value) <= int(limit):
            return [_check(name, "path" if of == "path" else "str(4096)", item) for item in value]
    raise ValueError(f"{name}: expected {kind}")


def validate(action_id: str, args: dict | None) -> dict:
    """The clean arguments of an action, or ValueError. A path argument `x` may come as `x_b` (b64u of its bytes),
    because a name need not be UTF-8; it is returned as `x` in the form os.fsencode turns back into those bytes."""
    spec = _entry(action_id)["args"]
    args = {} if args is None else args
    if not isinstance(args, dict):
        raise ValueError("args must be an object")
    paths = {name for name, kind in spec.items() if kind.rstrip("?") == "path" or kind.startswith("list(path,")}
    if unknown := set(args) - set(spec) - {f"{name}_b" for name in paths}:
        raise ValueError(f"unknown argument: {', '.join(sorted(map(str, unknown)))}")
    clean = {}
    for name, kind in spec.items():
        value, raw = args.get(name), args.get(f"{name}_b") if name in paths else None
        if value is not None:
            value = _check(name, kind.rstrip("?"), value)
        if raw is not None and kind.startswith("list("):
            limit = int(kind.rstrip("?")[:-1].split(",")[1])
            if not isinstance(raw, list) or len(raw) + len(value or []) > limit:
                raise ValueError(f"{name}_b: a list, at most {limit} items in all")
            value = (value or []) + [_path(name, os.fsdecode(unb64u(item))) for item in raw]
        elif raw is not None:
            if value is not None:
                raise ValueError(f"{name} or {name}_b, not both")
            value = _path(name, os.fsdecode(unb64u(raw)))
        if value is None:
            if not kind.endswith("?"):
                raise ValueError(f"{name} is missing")
            continue
        clean[name] = value
    return clean
