"""The line of the server and the invitation (contracts 27.2, 27.3): `vpc1.` and JSON. Somebody pasted it, so nothing
of it is believed before size, types, hosts and time are checked. ValueError carries the sentence for him."""
import base64
import hashlib
import json
import re
import secrets
import time

from vpc.common.protocol import INVITE_FAR, unb64u

PREFIX = "vpc1."
LONGEST = 16 * 1024
WRONG = "This is not a line of your server or an invitation. Copy the whole of it; it begins with vpc1."
ENDED = "This invitation ended at {}. Make a new one."
NAME = re.compile(r"[a-z][a-z0-9-]{0,19}")
TOKEN = re.compile(r"\d{3,20}:[A-Za-z0-9_-]{20,80}")
DOMAIN = re.compile(r"(?=.{4,200}$)[a-z0-9]([a-z0-9-]*[a-z0-9])?(\.[a-z0-9]([a-z0-9-]*[a-z0-9])?)+")
HEX = re.compile(r"[0-9a-f]{64}")


def _need(good: bool) -> None:
    if not good:
        raise ValueError(WRONG)


def _text(value, pattern: re.Pattern | None = None, longest: int = 200) -> str:
    _need(isinstance(value, str) and 0 < len(value) <= longest and value.isprintable())
    _need(pattern is None or pattern.fullmatch(value) is not None)
    return value


def _host(value, domain: str | None = None) -> str:
    """A name of a PC: below the domain of the same line when it has one."""
    host = _text(value, DOMAIN)
    _need(domain is None or re.fullmatch(rf"pc(-[a-z0-9]{{1,32}})?\.{re.escape(domain)}", host) is not None)
    return host


def _server(data: dict) -> dict:
    domain = _text(data.get("domain"), DOMAIN)
    front = data.get("front")
    _need(isinstance(front, dict))
    addr = _text(front.get("addr"))
    name, _, port = addr.rpartition(":")
    _need(name == f"pc.{domain}" and port.isdigit() and 0 < int(port) < 65536)
    out = {"domain": domain, "front": {"addr": addr, "cert_sha256": _text(front.get("cert_sha256"), HEX)},
           "join": _text(data.get("join"), HEX)}
    if (pc := data.get("pc")) is not None:
        _need(isinstance(pc, dict))
        out["pc"] = {"host": _host(pc.get("host"), domain)}
        if "key" in pc:
            out["pc"]["key"] = _text(pc["key"])
    return out


def _invitation(data: dict, now: float) -> dict:
    until = data.get("until")
    _need(type(until) is int and 0 < until < (now + INVITE_FAR if now else 2**40))     # now 0: its time was judged before
    if now > until:
        raise ValueError(ENDED.format(time.strftime("%H:%M", time.localtime(until))))
    sender = data.get("from")
    _need(isinstance(sender, dict) and type(sender.get("shared")) is bool)
    names = data.get("names", [])
    _need(isinstance(names, list) and len(names) <= 60)
    bot_id = sender.get("bot_id")
    out = {"until": until, "code": _text(data.get("code")),
           "from": {"name": _text(sender.get("name"), NAME), "host": _host(sender.get("host")),
                    "root_pub": _text(sender.get("root_pub")), "shared": sender["shared"],
                    "bot_id": bot_id if type(bot_id) is int else None},
           "names": [_text(one, NAME) for one in names]}
    if "bot" in data:
        out["bot"] = _text(data["bot"], TOKEN)
    if "login" in data:
        login = data["login"]
        _need(isinstance(login, dict))
        out["login"] = {"host": _host(login.get("host")), "key": _text(login.get("key"), longest=400)}
    if "device" in data:
        _need(isinstance(data["device"], dict))
        out["device"] = data["device"]
    return out


def read(text: str, now: float | None = None) -> dict:
    """{"v", "kind": "server" | "invite", …} with only the fields that were checked."""
    joined = "".join(text.split()) if isinstance(text, str) else ""     # a mail or a chat may have wrapped it
    _need(joined.startswith(PREFIX) and len(joined) <= LONGEST)
    try:
        data = json.loads(unb64u(joined[len(PREFIX):]))
    except (ValueError, RecursionError):
        raise ValueError(WRONG) from None
    _need(isinstance(data, dict) and data.get("v") == 1)
    invite = "code" in data or "until" in data
    out = {"v": 1, "kind": "invite" if invite else "server"}
    if not invite or "front" in data:       # an invitation of a PC without an address brings no server
        out |= _server(data)
    if invite:
        out |= _invitation(data, time.time() if now is None else now)
    return out


def name_of_key(key: str, domain: str) -> str:
    """The name belongs to the key, so no other PC can take it (27.2)."""
    return f"pc-{base64.b32encode(hashlib.sha256(key.encode()).digest()).decode().lower()[:16]}.{domain}"


def front_for(read_line: dict, saved: dict | None = None) -> dict:
    """{"host", "key"} of this PC for a line: the key of the line, else the one that was made before, else a new one."""
    pc = read_line.get("pc") or {}
    key = pc.get("key") or (saved or {}).get("key") or secrets.token_hex(32)
    return {"host": pc.get("host") or name_of_key(key, read_line["domain"]), "key": key}
