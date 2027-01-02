"""No program of the stand is told an address that leads off this PC, in its environment or in its settings: the stand
once dialled the server of the owner. Inside are the loopback and the names of the stand's PCs, which alone.py leads home."""
import ipaddress
import json
import re
from collections.abc import Iterator, Mapping
from pathlib import Path
from urllib.parse import urlsplit

import lists

HOSTS = {entry["host"] for entry in lists.ALL}
INSIDE = HOSTS | {host.partition(".")[2] for host in HOSTS} | {"localhost"}     # with their domain, of an invitation
# The address keys of a settings file. The door (Go) dials the first ones with the real resolver: a name of the stand
# would lead off this PC there, only alone.py leads it home, and that is for Python.
DIALLED = ("front.addr", "acme.directory", "dns")
NAMED = ("server.addr", "bot_api", "push_api")
URL = re.compile(r"[a-z][a-z0-9+.-]*://(?:[^\s/@,]*@)?(\[[^\]]*\]|[^\s/:,?#\"']*)", re.I)
PORT = re.compile(r"^(\[[^\]]+\]|[^:/\[\]]*\.[^:/\[\]]*|[a-z][a-z0-9-]*):\d{1,5}$", re.I)                  # host:port
NAME = re.compile(r"^([a-z0-9-]+\.)+(ai|app|cloud|co|com|de|dev|in|io|lan|local|me|net|org|sh|tech|us|xyz)\.?$", re.I)


def _number(word: str):
    try:
        return ipaddress.ip_address(word)
    except ValueError:
        return None


def _inside(host: str, names: set[str] = INSIDE) -> bool:
    host = host.strip("[]").rstrip(".").lower()
    number = _number(host)
    return host in names if number is None else number.is_loopback or number.is_unspecified


def _keyed(text: str) -> Iterator[str]:
    """When `text` is a settings file: the hosts of its address keys that are not on this PC, whatever their ending."""
    try:
        said = json.loads(text)
    except ValueError:
        return
    for keys, names in ((DIALLED, {"localhost"}), (NAMED, INSIDE)):
        for key in keys:
            value = said
            for part in key.split("."):
                value = value.get(part) if isinstance(value, dict) else None
            if isinstance(value, str):
                host = urlsplit(value if "://" in value else f"//{value}").hostname
                if host and not _inside(host, names):
                    yield host


def found(text: str) -> list[str]:
    """The hosts in `text` that lie outside this PC."""
    hosts = URL.findall(text)
    for word in re.split(r"[\s,;=\"'|@()<>]+", URL.sub(" ", text)):
        if not word.startswith(("/", ".", "~")):
            word = word.partition("/")[0]                   # a host with a path or a mask behind it; a path of files stays
        if port := PORT.match(word):
            hosts.append(port[1])
        elif NAME.match(word) or _number(word):
            hosts.append(word)
    return [*(host for host in hosts if host and not _inside(host)), *_keyed(text)]


def _settings(path: Path) -> list[Path]:
    """A settings file, and what its program reads beside it: the list of the PCs, the page, the peers."""
    try:
        said = json.loads(path.read_text())
    except ValueError:                          # a test may break one on purpose: its words are read all the same
        said = {}
    named = [path.with_name("pcs.json"), said.get("pcs"), said.get("page"),
             said.get("web_root") and f"{said['web_root']}/config.json",
             said.get("state_dir") and f"{said['state_dir']}/peers.json"]
    return [path, *(Path(one) for one in named if one and Path(one).is_file())]


def _told(env: Mapping[str, str]) -> Iterator[str]:
    for value in env.values():
        yield value
        if value.endswith(".json") and Path(value).is_file():
            yield from (file.read_text() for file in _settings(Path(value)))


def refuse(name: str, env: Mapping[str, str]) -> None:
    """RuntimeError when the program `name`, started with `env`, would be told an address outside this PC."""
    if bad := sorted({host for text in _told(env) for host in found(text)}):
        raise RuntimeError(f"{name} is not started: outside this PC: {', '.join(bad)}")


def inherited(env: Mapping[str, str]) -> dict[str, str]:
    """The environment of whoever runs the stand, without what points off this PC."""
    return {key: value for key, value in env.items() if not found(value)}
