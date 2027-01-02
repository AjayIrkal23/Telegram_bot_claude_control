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


def _rules(text: str) -> list[tuple[list[str], dict]]:
    """Each rule with what ufw needs to know it again: its action and logging as they were given."""
    found = []
    for line in text.splitlines():
        try:
            words = shlex.split(line)
        except ValueError:
            continue
        if len(words) < 3 or words[0] != "ufw" or words[1] not in _OPS:
            continue                                    # the headline, and `ufw route`: what only passes through
        action, words = words[1], words[2:]
        op = _OPS[action]
        if words[-2:-1] == ["comment"]:
            words = words[:-2]
        if words[:1] == ["out"]:
            continue
        head = [action, *[word for word in words if word in ("log", "log-all")]]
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
        found.append((head, rule))
    return found


def rules(text: str) -> list[dict]:
    """The lines of `ufw show added`, in their order, because the first that fits decides. proto and from are empty for
    any. A port that is no number is a range, an app's name, or a rule that is narrower than these four words say."""
    return [rule for _, rule in _rules(text)]


def _covers(rule: dict, port: int, proto: str) -> bool:
    """Whether a rule is about this port: 22, 20:25, 22,80 or any."""
    spans = [part.split(":") for part in str(rule["port"]).split(",")]
    if rule["proto"] not in ("", proto):
        return False
    return rule["port"] == "any" or any(
        all(end.isdigit() for end in span) and int(span[0]) <= port <= int(span[-1]) for span in spans)


def _narrow(rule: dict) -> dict[str, str]:
    """The parts of a rule for one network port or one address of the PC, which `port` holds as ufw's words."""
    return _parts(str(rule["port"]).split())


def _shuts(rule: dict, port: int, proto: str) -> bool:
    """A deny for everybody. One for a single network port or address of the PC is one too: his link may be that one."""
    if rule["op"] != "deny" or rule["from"]:
        return False
    if parts := _narrow(rule):
        rule = {"port": parts.get("to port", "any"), "proto": rule["proto"]}
    return "from port" not in parts and _covers(rule, port, proto)


def _first(found: list[dict], port: int, proto: str) -> str:
    """What the first rule about this port says: allow, deny, or "" when there is none. An allow rule, also one for some
    addresses only. One for every port at once does not count: it says nothing about this one."""
    for rule in found:
        if rule["op"] == "allow" and rule["port"] != "any" and _covers(rule, port, proto):
            return "allow"
        if _shuts(rule, port, proto):
            return "deny"
    return ""


def allowed(found: list[dict], port: int, proto: str) -> bool:
    return _first(found, port, proto) == "allow"


def _in_vain(found: list[dict], port: int, proto: str, source: str) -> bool:
    """Whether a new allow rule would come behind a deny for everybody. ufw puts it into the place of a deny for exactly
    the same, else at the end."""
    for rule in found:
        if (rule["port"], rule["proto"], _source(rule["from"])) == (port, proto, source):
            return False
        if not _narrow(rule) and _shuts(rule, port, proto):
            return True
    return False


def _outside(addr: str) -> bool:
    try:
        ip = ipaddress.ip_address(addr.split("%")[0])
    except ValueError:
        return True                                     # "*": every address
    return not (getattr(ip, "ipv4_mapped", None) or ip).is_loopback  # Python 3.10 does not see through the mapping


async def _default(status: str) -> str:
    """What happens to whoever no rule names. While ufw is off it does not say, but its settings do."""
    found = re.search(r"^Default: (allow|deny|reject) \(incoming\)", status, re.M)
    if found:
        return found[1]
    with errors(), open(DEFAULTS, encoding="utf-8", errors="replace") as file:
        found = re.search(r'^DEFAULT_INPUT_POLICY="?(ACCEPT|DROP|REJECT)', file.read(), re.M)
    return {"ACCEPT": "allow", "REJECT": "reject"}.get(found[1] if found else "", "deny")


async def look(rctx) -> tuple[list[tuple[list[str], dict]], dict]:
    """(the rules as _rules reads them, the answer of net.firewall.status)"""
    status = await out(rctx, ["ufw", "status", "verbose"])
    active = re.search(r"^Status: (active|inactive)$", status, re.M)
    if not active:
        raise VpcError("failed", "The firewall does not say how it is.")
    pairs, default = _rules(await out(rctx, ["ufw", "show", "added"])), await _default(status)
    found, closing = [rule for _, rule in pairs], {}
    for row in listening(await out(rctx, LISTENING)):
        key = (row["port"], row["proto"])
        # Docker goes past this firewall, and its own program listens for what it publishes
        if _outside(row["addr"]) and row["process"] != "docker-proxy" and key not in _BY_ITSELF \
                and (_first(found, *key) or default) != "allow":
            closing.setdefault(key, {"port": row["port"], "proto": row["proto"], "process": row["process"]})
    return pairs, {"active": active[1] == "active", "default_in": default, "rules": found,
                   "ssh_allowed": allowed(found, *SSH), "would_close": [closing[key] for key in sorted(closing)]}


async def status(rctx, args: dict, secret: dict) -> dict:
    return (await look(rctx))[1]


async def enable(rctx, args: dict, secret: dict) -> dict:
    nm.settled(rctx)
    (_, now), word = await look(rctx), "on" if args["on"] else "off"
    if now["active"] == args["on"]:
        raise VpcError("refused", f"The firewall is {word} already.")
    if args["on"] and _first(now["rules"], *SSH) == "deny":
        raise VpcError("refused", "One of the rules keeps SSH (port 22) out. Take that one away on the PC first.")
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
    if not found.prefixlen:                             # everybody: ufw writes such a rule without `from`
        return ""
    return str(found.network_address) if found.prefixlen == found.max_prefixlen else str(found)


def _file(path: str) -> dict:
    with errors(), open(path, "rb") as file:
        return {"b64": base64.b64encode(file.read()).decode(), "mode": stat.S_IMODE(os.fstat(file.fileno()).st_mode)}


async def rule(rctx, args: dict, secret: dict) -> dict:
    """The way back are ufw's own files as they were, so a rule comes back to its place among the others."""
    nm.settled(rctx)
    port, proto, source, delete = args["port"], args.get("proto") or "", _source(args.get("from")), args["op"] == "delete"
    if not proto and not delete:                        # empty: the rule that `ufw allow 80` wrote
        raise VpcError("bad_args", "Allow a port for tcp or for udp.")
    pairs, now = await look(rctx)
    there = [(head, rule) for head, rule in pairs if (rule["op"], rule["port"], rule["proto"]) == ("allow", port, proto)
             and _source(rule["from"]) == source]
    if delete and not there:
        raise VpcError("not_found", "There is no such rule for exactly this port, protocol and address.")
    if there and not delete:
        raise VpcError("refused", "That rule is there already.")
    if not delete and _in_vain(now["rules"], port, proto, source):
        raise VpcError("refused", f"A rule before it closes {port}/{proto} for everybody, so this one would do "
                                  "nothing. Change that one on the PC first.")
    left = [rule for rule in now["rules"] if rule not in [one for _, one in there]]
    if delete and now["active"] and now["ssh_allowed"] and not allowed(left, *SSH):
        raise VpcError("refused", f"The firewall is on, and nobody would get in to {rctx.config.pc} by SSH any more.")
    spec = f"{port}/{proto}" if proto else str(port)
    words = [*(["proto", proto] if proto else []), "from", source, "to", "any", "port", str(port)] if source else [spec]

    async def apply() -> None:
        if not delete:
            await out(rctx, ["ufw", "allow", *words])
            return
        said = await out(rctx, ["ufw", "delete", *there[0][0], *words])
        if "non-existent" in said and not re.search(r"^Rules? (deleted|updated)", said, re.M):
            raise VpcError("failed", "ufw did not find that rule, so nothing was deleted.")  # it ends with 0
    files = await asyncio.to_thread(lambda: {path: _file(path) for path in RULES})
    return await nm.change(rctx, f"Firewall rule {spec}", [], apply, [["ufw", "reload"]], files=files)
