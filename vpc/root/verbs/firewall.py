"""net.firewall.*: ufw. The app's own link goes outwards, so a closed port never cuts it, and Keep works although others
are shut out. Therefore the sheet names what would close, and SSH, which only somebody at the PC could open again, has
to have its rule before and as long as the firewall is on."""
import asyncio
import base64
import ipaddress
import os
import re
import shlex
import stat

from vpc.common.files.paths import errors
from vpc.common.protocol import VpcError

from . import nm
from .common import out
from .ports import LISTENING, listening

DEFAULTS = "/etc/default/ufw"
RULES = ("/etc/ufw/user.rules", "/etc/ufw/user6.rules")
SSH = (22, "tcp")
# ufw lets these in by itself: DHCP, mDNS, UPnP (its before.rules)
_BY_ITSELF = {(68, "udp"), (546, "udp"), (5353, "udp"), (1900, "udp")}
_OPS = {"allow": "allow", "limit": "allow", "deny": "deny", "reject": "deny"}


def _parts(words: list[str]) -> dict[str, str]:
    """`in on eth0 from 1.2.3.0/24 port 5 to any port 22 proto tcp`, as ufw writes a rule out."""
    found, side, rest = {}, "", iter(words)
    for word in rest:
        if word in ("from", "to"):
            side, found[word] = word, next(rest, "")
        elif word in ("port", "app"):
            found[f"{side} port"] = next(rest, "")
        elif word in ("proto", "on"):
            found[word] = next(rest, "")
    return found


def rules(text: str) -> list[dict]:
    """The lines of `ufw show added`, in their order, because the first that fits decides. proto and from are empty for
    any. A port that is no number is a range, an app's name, or a rule that is narrower than these four words say."""
    found = []
    for line in text.splitlines():
        try:
            words = shlex.split(line)
        except ValueError:
            continue
        if len(words) < 3 or words[0] != "ufw" or words[1] not in _OPS:
            continue                                    # the headline, and `ufw route`: what only passes through
        op, words = _OPS[words[1]], words[2:]
        if words[-2:-1] == ["comment"]:
            words = words[:-2]
        if words[:1] == ["out"]:
            continue
        words = [word for word in words if word not in ("in", "log", "log-all")]
        if len(words) == 1:                             # 22/tcp, 22, 5900:5903/tcp, OpenSSH
            port, _, proto = words[0].partition("/")
            rule = {"op": op, "port": port, "proto": proto, "from": ""}
        else:
            parts = _parts(words)
            narrow = "on" in parts or "from port" in parts or parts.get("to", "any") != "any"
            rule = {"op": op, "port": " ".join(words) if narrow else parts.get("to port", "any"),
                    "proto": parts.get("proto", ""), "from": parts.get("from", "any").replace("any", "")}
        rule["port"] = int(rule["port"]) if rule["port"].isdigit() else rule["port"]
        found.append(rule)
    return found


def _covers(rule: dict, port: int, proto: str) -> bool:
    """Whether a rule is about this port: 22, 20:25, 22,80 or any."""
    spans = [part.split(":") for part in str(rule["port"]).split(",")]
    if rule["proto"] not in ("", proto):
        return False
    return rule["port"] == "any" or any(
        all(end.isdigit() for end in span) and int(span[0]) <= port <= int(span[-1]) for span in spans)


def allowed(found: list[dict], port: int, proto: str) -> bool:
    """An allow rule, also one for some addresses only, that no deny for everybody stands before. One for every port at
    once does not count: it says nothing about this one."""
    for rule in found:
        if _covers(rule, port, proto):
            if rule["op"] == "allow" and rule["port"] != "any":
                return True
            if rule["op"] == "deny" and not rule["from"]:
                return False
    return False


def _outside(addr: str) -> bool:
    try:
        return not ipaddress.ip_address(addr.split("%")[0]).is_loopback
    except ValueError:
        return True                                     # "*": every address


async def _default(status: str) -> str:
    """What happens to whoever no rule names. While ufw is off it does not say, but its settings do."""
    found = re.search(r"^Default: (allow|deny|reject) \(incoming\)", status, re.M)
    if found:
        return found[1]
    with errors(), open(DEFAULTS, encoding="utf-8", errors="replace") as file:
        found = re.search(r'^DEFAULT_INPUT_POLICY="?(ACCEPT|DROP|REJECT)', file.read(), re.M)
    return {"ACCEPT": "allow", "REJECT": "reject"}.get(found[1] if found else "", "deny")


async def look(rctx) -> dict:
    status = await out(rctx, ["ufw", "status", "verbose"])
    active = re.search(r"^Status: (active|inactive)$", status, re.M)
    if not active:
        raise VpcError("failed", "The firewall does not say how it is.")
    found, default = rules(await out(rctx, ["ufw", "show", "added"])), await _default(status)
    closing = {}
    for row in listening(await out(rctx, LISTENING)) if default != "allow" else ():
        key = (row["port"], row["proto"])
        # Docker goes past this firewall, and its own program listens for what it publishes
        if _outside(row["addr"]) and row["process"] != "docker-proxy" and key not in _BY_ITSELF \
                and not allowed(found, *key):
            closing.setdefault(key, {"port": row["port"], "proto": row["proto"], "process": row["process"]})
    return {"active": active[1] == "active", "default_in": default, "rules": found,
            "ssh_allowed": allowed(found, *SSH), "would_close": [closing[key] for key in sorted(closing)]}


async def status(rctx, args: dict, secret: dict) -> dict:
    return await look(rctx)


async def enable(rctx, args: dict, secret: dict) -> dict:
    nm.settled(rctx)
    now, word = await look(rctx), "on" if args["on"] else "off"
    if now["active"] == args["on"]:
        raise VpcError("refused", f"The firewall is {word} already.")
    if args["on"] and not now["ssh_allowed"]:
        raise VpcError("refused", "First allow port 22 (SSH). Without that rule nobody gets in from outside any more.")
    on, off = ["ufw", "--force", "enable"], ["ufw", "--force", "disable"]

    async def apply() -> None:
        await out(rctx, on if args["on"] else off)
    return await nm.change(rctx, f"Firewall {word}", [], apply, [off if args["on"] else on])


def _source(text: str | None) -> str:
    if text in (None, "", "any"):
        return ""
    try:
        found = ipaddress.ip_network(text, strict=False)
    except ValueError:
        raise VpcError("bad_args", "From: an address, or a network as 192.168.1.0/24.") from None
    return str(found.network_address) if found.prefixlen == found.max_prefixlen else str(found)


def _file(path: str) -> dict:
    with errors(), open(path, "rb") as file:
        return {"b64": base64.b64encode(file.read()).decode(), "mode": stat.S_IMODE(os.fstat(file.fileno()).st_mode)}


async def rule(rctx, args: dict, secret: dict) -> dict:
    """The way back are ufw's own files as they were, so a rule comes back to its place among the others."""
    nm.settled(rctx)
    port, proto, source, delete = args["port"], args["proto"], _source(args.get("from")), args["op"] == "delete"
    now = await look(rctx)
    there = [rule for rule in now["rules"] if (rule["op"], rule["port"], rule["proto"]) == ("allow", port, proto)
             and _source(rule["from"]) == source]
    if delete and not there:
        raise VpcError("not_found", "There is no such rule for exactly this port, protocol and address.")
    if there and not delete:
        raise VpcError("refused", "That rule is there already.")
    left = [rule for rule in now["rules"] if rule not in there]
    if delete and now["active"] and now["ssh_allowed"] and not allowed(left, *SSH):
        raise VpcError("refused", f"The firewall is on, and nobody would get in to {rctx.config.pc} by SSH any more.")
    words = ["proto", proto, "from", source, "to", "any", "port", str(port)] if source else [f"{port}/{proto}"]

    async def apply() -> None:
        await out(rctx, ["ufw", *(["delete"] if delete else []), "allow", *words])
    files = await asyncio.to_thread(lambda: {path: _file(path) for path in RULES})
    return await nm.change(rctx, f"Firewall rule {port}/{proto}", [], apply, [["ufw", "reload"]], files=files)
