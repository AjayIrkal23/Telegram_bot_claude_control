"""The wire forms that two parts share: contracts 1 (lp, b64u) and 5.5 (error and close codes)."""
import base64
import re
import struct

APP_NAME = "Docketrun Assist"           # every text the owner sees says this (contracts 1); inside it stays vpc
CODES = ("bad_args", "unknown_action", "need_signed", "not_found", "not_supported", "locked", "need_pin", "wrong_pin",
         "wrong_token", "locked_out", "need_pin_setup", "wrong_login", "login_held", "need_phone", "not_shown",
         "pass_refused", "clock_wrong", "need_danger", "refused", "busy", "failed", "timeout")
CLOSE_NOT_ALLOWED, CLOSE_LOCKED_OUT, CLOSE_NO_AUTH, CLOSE_TOO_BIG, CLOSE_RESTARTING = 4001, 4003, 4008, 4009, 1012
INVITE_LIFE = 86400                     # s that an invitation is good for (contracts 27.3)
INVITE_FAR = INVITE_LIFE + 86400        # an end further ahead was put off; the second day is for clocks that differ
_B64U = re.compile(r"[A-Za-z0-9_-]*")


class VpcError(Exception):
    """An answer `ok: false`: a code of CODES, one line for the owner, and what the app needs to go on."""

    def __init__(self, code: str, msg: str, extra: dict | None = None):
        super().__init__(msg)
        self.code, self.msg, self.extra = code, msg, extra or {}


def lp(*parts: str | bytes) -> bytes:
    """Each part preceded by its length as 2 bytes big-endian; text is UTF-8."""
    out = []
    for part in parts:
        data = part.encode() if isinstance(part, str) else part
        if len(data) > 0xFFFF:
            raise ValueError("a part of lp() is longer than 65535 bytes")
        out += [struct.pack(">H", len(data)), data]
    return b"".join(out)


def b64u(data: bytes) -> str:
    return base64.urlsafe_b64encode(data).rstrip(b"=").decode()


def unb64u(text: str) -> bytes:
    """Strict: only the base64url alphabet, no padding. ValueError otherwise."""
    if not isinstance(text, str) or not _B64U.fullmatch(text) or len(text) % 4 == 1:
        raise ValueError("not base64url without padding")
    return base64.urlsafe_b64decode(text + "=" * (-len(text) % 4))
