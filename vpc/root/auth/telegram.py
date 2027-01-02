"""Telegram's signed init_data (contracts 7): checked with Telegram's own Ed25519 key, never with the bot's token,
which girni holds too and with which anybody could make a `hash` that fits."""
import json
from urllib.parse import parse_qsl

from cryptography.exceptions import InvalidSignature
from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PublicKey

from vpc.common.protocol import VpcError, unb64u

AGE_PAIR, AGE_AUTH, AHEAD = 3600, 12 * 3600, 60
_BAD = "Telegram's data is not right. Close the app and open it again from the bot."


def verify(init_data: object, config, now: float, max_age: int) -> int:
    """The id of the owner who opened the app. bad_init_data or not_owner otherwise."""
    bad = VpcError("bad_init_data", _BAD)
    if not isinstance(init_data, str) or not 0 < len(init_data.encode("utf-8", "replace")) <= 4096:
        raise bad
    try:
        pairs = parse_qsl(init_data, keep_blank_values=True, strict_parsing=True, max_num_fields=64)
        fields = dict(pairs)
        if len(fields) != len(pairs):
            raise bad
        signature = unb64u(fields.pop("signature"))
        fields.pop("hash", None)
        text = "WebAppData\n" + "\n".join(f"{key}={fields[key]}" for key in sorted(fields))
        key = Ed25519PublicKey.from_public_bytes(bytes.fromhex(config.telegram_key))
        bots = (*config.bot_ids, *config.peer_bots())      # a page of another PC's bot speaks to this one too (27.7)
        if not any(_fits(key, signature, f"{bot}:{text}".encode()) for bot in bots):
            raise bad
        when, user = fields["auth_date"], json.loads(fields["user"])["id"]
        if not (when.isascii() and when.isdigit()) or type(user) is not int:
            raise bad
        age = now - int(when)
    except (ValueError, KeyError, TypeError, RecursionError):
        raise bad from None
    if age < -AHEAD:
        raise VpcError("bad_init_data", "The clock of this PC is behind. Set it right, then open the app again.")
    if age > max_age:
        raise VpcError("bad_init_data", "The app has been open too long. Close it and open it again from the bot.")
    if user not in config.owner_ids:
        raise VpcError("not_owner", "This PC does not belong to that Telegram account.")
    return user


def _fits(key: Ed25519PublicKey, signature: bytes, message: bytes) -> bool:
    try:
        key.verify(signature, message)
        return True
    except InvalidSignature:
        return False
