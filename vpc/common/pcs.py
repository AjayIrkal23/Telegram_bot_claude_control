"""Which PCs there are, their system and whether others use one (contracts 27.1, 30.1). Nothing else reads the list.

On an installed PC the list is pcs.json in /etc/vpc, which vpc-root writes. A working copy without one has the file of the
repository, `vpc/pcs.json`. A file is read again when its time has changed; one that cannot be read keeps what was read
before, because a half written list must not turn a shared PC into one of his alone."""
from __future__ import annotations

import json
import os
import sys
from dataclasses import dataclass
from pathlib import Path

NAME = "pcs.json"
PCS_FILE = Path("/etc/vpc") / NAME
AGENT = Path("~/.config/vpc/agent.json")
ROOT = Path("/etc/vpc/root.json")
SETUP = Path("/etc/vpc/setup.json")
COPY = Path(__file__).resolve().parents[1] / NAME  # of the repository: it is not in the release

_given: dict | None = None  # the settings of the program that runs
_listing: Path | None = None  # its file of the list, for a program whose settings do not name one
_read: dict[Path, tuple] = {}  # path -> (stamp, content)


@dataclass(frozen=True)
class Peer:
    host: str
    name: str
    system: str
    shared: bool
    page: str = "none"
    root_pub: str = ""
    bot_id: int | None = None
    wake: str = ""
    away: bool = False


def use(settings: dict | None, folder: Path | str | None = None) -> None:
    """A program says its settings (agent.json, root.json) once at its start. None: they are looked for again.
    folder: where its list lies, for a program whose settings do not name the file."""
    global _given, _listing
    _given, _listing = settings, Path(folder) / NAME if folder else None


def listed(folder: Path) -> bool:
    """Whether a list of PCs has been written there."""
    return (folder / NAME).exists()


def _json(path: Path):
    """What lies in the file; what was read before when it is half written now; None when there is no file."""
    path = Path(os.path.expanduser(path))
    try:
        found = os.stat(path)
    except OSError as error:
        if isinstance(error, FileNotFoundError):
            _read.pop(path, None)
            return None
        return _read.get(path, (None, None))[1]
    stamp = found.st_mtime_ns, found.st_size, found.st_ino
    if _read.get(path, (None,))[0] != stamp:
        try:
            content = json.loads(path.read_text("utf-8"))
        except (OSError, ValueError):
            return _read.get(path, (None, None))[1]
        if not isinstance(content, (dict, list)):
            return _read.get(path, (None, None))[1]
        _read[path] = stamp, content
    return _read[path][1]


def _settings() -> dict:
    if _given is not None:
        return _given
    testing = os.environ.get("VPC_TEST") == "1" and getattr(os, "geteuid", lambda: 1)() != 0
    for name, usual in (("VPC_AGENT_CONFIG", AGENT), ("VPC_ROOT_CONFIG", ROOT)):
        found = _json(Path(testing and os.environ.get(name) or usual))
        if isinstance(found, dict):
            return found
    return {}


def _list():
    settings = _settings()
    if settings.get("pcs"):
        path = Path(settings["pcs"])
    else:
        path = _listing or PCS_FILE
        if not path.exists() and COPY.exists():
            path = COPY
    return _json(path)


def _peer(entry, **more) -> Peer | None:
    if not isinstance(entry, dict) or not isinstance(entry.get("name"), str) or not entry["name"]:
        return None

    def text(key: str, usual: str = "") -> str:
        return entry[key] if isinstance(entry.get(key), str) else usual

    bot = entry.get("bot_id")
    return Peer(**{"host": text("host"), "name": entry["name"], "system": text("system", "linux"),
                   "shared": entry.get("shared") is not False, "page": text("page", "none"),
                   "root_pub": text("root_pub"), "bot_id": bot if type(bot) is int else None,
                   "wake": text("wake"), "away": entry.get("away") is True} | more)


def _entries(key: str) -> tuple[Peer, ...]:
    found = _list()
    if isinstance(found, dict):
        rows = found.get(key)
    else:  # the file of the repository names every PC, the own one too
        rows = found if key == "peers" else None
    return tuple(p for p in map(_peer, rows if isinstance(rows, list) else ()) if p)


def _named() -> tuple[str, str, bool | None]:
    """(name, host, shared) of this PC; shared None: only the name is known."""
    settings = _settings()
    if settings.get("pc"):
        return str(settings["pc"]), str(settings.get("host") or ""), settings.get("shared") is not False
    setup = _json(SETUP)  # a PC with the bot alone has no other settings
    if isinstance(setup, dict) and setup.get("name"):
        shared = setup.get("shared")
        return str(setup["name"]), "", (shared.get("who", "no") != "no") if isinstance(shared, dict) else True
    return os.environ.get("PC_NAME", ""), "", None


def me() -> Peer:
    name, host, shared = _named()
    listed = next((p for p in _entries("peers") if p.name == name), None)
    if listed and shared is None:
        host, shared = listed.host, listed.shared
    system = listed.system if listed else "windows" if sys.platform == "win32" else "linux"
    return Peer(host, name, system, shared is not False, root_pub=listed.root_pub if listed else "",
                bot_id=listed.bot_id if listed else None, wake=listed.wake if listed else "")


def peers() -> tuple[Peer, ...]:
    """The PCs that are joined with this one, also those that are away."""
    name = _named()[0]
    return tuple(p for p in _entries("peers") if p.name != name)


def others() -> tuple[Peer, ...]:
    """PCs that this one knows only through the listing PC. The board of the bot is not read here (26.5)."""
    return _entries("others")


def known(me: str) -> tuple[Peer, ...]:
    """Every PC that can be reached from the one named `me`: peers() and others() without it."""
    return tuple(p for p in _entries("peers") + _entries("others") if p.name != me)


def _find(name: str) -> Peer | None:
    mine = me()
    if mine.name and name == mine.name:
        return mine
    return next((p for p in peers() + others() if p.name == name), None)


def is_shared(name: str) -> bool:
    """A PC that nothing names counts as shared."""
    found = _find(name)
    return True if found is None else found.shared


def system_of(name: str) -> str:
    """"linux" or "windows" (contracts 24); a PC without one counts as linux."""
    found = _find(name)
    return found.system if found else "linux"


def by_host(host: str) -> Peer | None:
    return next((p for p in (me(),) + peers() + others() if host and p.host == host), None)


def holders() -> list[str]:
    """The shared PCs that have the bot of this one: each of them holds its token (security.md 1)."""
    mine = me()
    every = ((mine,) if mine.name else ()) + peers() + others()
    return [p.name for p in every if p.shared and (mine.bot_id is None or p.bot_id in (None, mine.bot_id))]


def origins() -> list[str]:
    """The pages that this PC accepts, its own one last."""
    found = _list()
    given = found.get("origins") if isinstance(found, dict) else _settings().get("origins")
    return [str(o) for o in given] if isinstance(given, list) else []
