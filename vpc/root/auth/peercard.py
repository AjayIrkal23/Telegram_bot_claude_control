"""What another PC says of itself (contracts 27.4, 27.5): every field is a stranger's text."""
import re

from vpc.common.protocol import VpcError

NAME = re.compile(r"[a-z][a-z0-9-]{0,19}")
RESERVED = ("setup", "all", "both")
HOST = re.compile(r"[a-z0-9]([a-z0-9-]{0,61}[a-z0-9])?([.][a-z0-9]([a-z0-9-]{0,61}[a-z0-9])?)+")
MAC = re.compile(r"[0-9a-fA-F]{2}(:[0-9a-fA-F]{2}){5}")
BUILD = re.compile(r"[0-9A-Za-z._-]{1,40}")
SYSTEMS = ("linux", "windows")
MOST_OTHERS = 50


def good_name(name) -> bool:
    return isinstance(name, str) and bool(NAME.fullmatch(name)) and name not in RESERVED


def good_host(host) -> bool:
    return isinstance(host, str) and len(host) <= 200 and bool(HOST.fullmatch(host))


def number(value) -> int | None:
    """A bot id, or None."""
    return value if type(value) is int and 0 < value < 2**63 else None


def _basics(card) -> bool:
    return isinstance(card, dict) and good_name(card.get("name")) and card.get("system") in SYSTEMS \
        and isinstance(card.get("shared"), bool)


def read(card, host: str) -> dict:
    """{name, system, shared, wake, bot_id, build, others} of the card of the PC at `host`."""
    if not _basics(card) or card.get("host") != host:
        raise VpcError("bad_args", "That is no card of this PC.")
    bot = card["bot"] if isinstance(card.get("bot"), dict) else {}
    wake, build = card.get("wake"), card.get("build")
    listed = card["others"] if isinstance(card.get("others"), list) else []
    others = [{**{key: one[key] for key in ("name", "host", "system", "shared")},
               **({"bot_id": number(one.get("bot_id"))} if number(one.get("bot_id")) else {})}
              for one in listed[:MOST_OTHERS] if _basics(one) and good_host(one.get("host"))]
    return {"name": card["name"], "system": card["system"], "shared": card["shared"],
            "wake": wake.lower() if isinstance(wake, str) and MAC.fullmatch(wake) else "",
            "bot_id": number(bot.get("id")) or number(card.get("bot_id")),
            "build": build if isinstance(build, str) and BUILD.fullmatch(build) else "", "others": others}
