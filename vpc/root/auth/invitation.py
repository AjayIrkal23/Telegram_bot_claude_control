"""The invitation line as vpc-root reads it (contracts 27.3). Somebody pasted it, so size, types, names and keys
are checked first. The installer has its own reader (install/line.py): vpc-root never runs code of the installer."""
import json

from vpc.common.protocol import VpcError, unb64u

from . import keys, peercard
from .devices import PLATFORMS

LONGEST = 16 * 1024
WRONG = "This is not an invitation. Copy the whole of it; it begins with vpc1."


def _device(found) -> dict | None:
    """The device of the line, or None when it is not in order."""
    try:
        keys.public_key(keys.raw(found["pub"], 65, "pub"))
        if found["platform"] in PLATFORMS and found["door"] in ("tg", "web") and isinstance(found["origin"], str) \
                and isinstance(found["label"], str) and len(found["label"]) <= 100:
            return {key: found[key] for key in ("pub", "label", "platform", "door", "origin")}
    except (VpcError, ValueError, KeyError, TypeError):
        pass
    return None


def read(line: str) -> dict:
    """{until, code: bytes, from: {name, host, root_pub, shared, bot_id}, device?, login?}; bad_args otherwise."""
    joined = "".join(line.split())          # a mail or a chat may have wrapped it
    wrong = VpcError("bad_args", WRONG)
    if not joined.startswith("vpc1.") or len(joined) > LONGEST:
        raise wrong
    try:
        data = json.loads(unb64u(joined[5:]))
        sender, code, until = data["from"], unb64u(data["code"]), data["until"]
        keys.public_key(keys.raw(sender["root_pub"], 65, "root_pub"))
        if data["v"] != 1 or type(until) is not int or not 0 < until < 2**40 or len(code) != 16 \
                or not peercard.good_name(sender["name"]) or not peercard.good_host(sender["host"]) \
                or type(sender["shared"]) is not bool:
            raise wrong
    except (ValueError, KeyError, TypeError, AttributeError, RecursionError, VpcError):
        raise wrong from None
    out = {"until": until, "code": code, "from": {
        **{key: sender[key] for key in ("name", "host", "root_pub", "shared")},
        **({"bot_id": bot} if (bot := peercard.number(sender.get("bot_id"))) else {})}}
    if device := _device(data.get("device")):
        out["device"] = device
    login = data.get("login")
    if isinstance(login, dict) and peercard.good_host(login.get("host")):
        try:
            keys.public_key(keys.raw(login.get("key"), 65, "key"))
            out["login"] = {"host": login["host"], "key": login["key"]}
        except (VpcError, ValueError):
            pass
    return out
