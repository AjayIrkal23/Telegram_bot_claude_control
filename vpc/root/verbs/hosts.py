"""net.hosts.set: entries of /etc/hosts. An entry for the wrong name can cut the link, so the file as it was goes into
the pending file before it changes."""
import base64
import ipaddress
import os
import re
import stat

from vpc.common.files.paths import errors
from vpc.common.protocol import VpcError

from . import nm
from .common import write

HOSTS = "/etc/hosts"
_NAME = re.compile(r"(?=.{1,253}$)[A-Za-z0-9_]([A-Za-z0-9_-]{0,62})(\.[A-Za-z0-9_][A-Za-z0-9_-]{0,62})*")


def _entries(given: list[str]) -> list[tuple[str, str]]:
    found = []
    for text in given:
        parts = text.split(" ")
        try:
            ip = ipaddress.ip_address(parts[0])
        except ValueError:
            ip = None
        if len(parts) != 2 or ip is None or "%" in text or not _NAME.fullmatch(parts[1]):
            raise VpcError("bad_args", "An entry is an address, a space and a name.")
        found.append((str(ip), parts[1]))
    return found


def _is(word: str, ip: str) -> bool:
    try:
        return ipaddress.ip_address(word) == ipaddress.ip_address(ip)
    except ValueError:
        return False


def _find(lines: list[str], ip: str, name: str) -> int | None:
    """The line that says this. A line may name several, and end in a comment."""
    for number, line in enumerate(lines):
        words = line.split("#")[0].split()
        if words and _is(words[0], ip) and name.lower() in [word.lower() for word in words[1:]]:
            return number
    return None


def _needed(ip: str, name: str) -> bool:
    """What programs of the system look for: localhost and the name of the PC, for which Debian has 127.0.1.1. Another
    name for the PC itself is one that he added."""
    name, own = name.lower(), os.uname().nodename.lower()
    return ipaddress.ip_address(ip).is_loopback and (
        ip == "127.0.1.1" or name.startswith(("localhost", "ip6-")) or name == own or name.startswith(f"{own}."))


def edited(text: str, add: list[tuple[str, str]], remove: list[tuple[str, str]]) -> str:
    """Everything else in the file stays as it is, letter for letter."""
    lines = text.split("\n")        # not splitlines(): it also breaks at characters that end no line for the system
    if not lines[-1]:
        lines.pop()
    for ip, name in remove:
        if _needed(ip, name):
            raise VpcError("refused", f"The PC needs its own entry {ip} {name}.")
        if (number := _find(lines, ip, name)) is None:
            raise VpcError("not_found", f"There is no entry {ip} {name}.")
        head, mark, comment = lines[number].partition("#")
        words = [word for word in head.split() if word.lower() != name.lower()]
        lines[number:number + 1] = [" ".join(words) + (f" #{comment}" if mark else "")] if len(words) > 1 else []
    for ip, name in add:
        if _find(lines, ip, name) is not None:
            raise VpcError("refused", f"There is an entry {ip} {name} already.")
        lines.append(f"{ip}\t{name}")
    return "\n".join(lines) + "\n"


async def change(rctx, args: dict, secret: dict) -> dict:
    nm.settled(rctx)
    add, remove = _entries(args.get("add") or []), _entries(args.get("remove") or [])
    if not add and not remove:
        raise VpcError("bad_args", "Nothing to add or to remove.")
    path = os.path.realpath(HOSTS)

    def new() -> tuple[bytes, bytes, int]:
        with errors(), open(path, "rb") as file:
            old, mode = file.read(), stat.S_IMODE(os.fstat(file.fileno()).st_mode)
        return old, edited(old.decode("utf-8", "surrogateescape"), add, remove).encode("utf-8", "surrogateescape"), mode
    old, _, mode = new()                                # refuses now what cannot be done

    async def apply() -> None:
        await write(rctx, path, *new()[1:])             # what another program wrote meanwhile stays in it
    files = {path: {"b64": base64.b64encode(old).decode(), "mode": mode}}
    return await nm.change(rctx, "The names of other devices", [], apply, [], files=files)
