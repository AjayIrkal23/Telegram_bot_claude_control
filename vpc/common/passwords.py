"""The one rule for the name and the password of the web login (contracts 25.1), for vpc-root, `sudo vpc login` and the
setup. passwords.gz holds the 31,144 entries of 12 bytes or more of SecLists' Pwdb_top-1000000.txt (MIT, commit
0aa4d39c)."""
import gzip
import re
import unicodedata
from functools import lru_cache
from pathlib import Path

LIST = Path(__file__).with_name("passwords.gz")
_NAME = re.compile(r"[a-z0-9._@-]{3,64}")
NAME = "3 to 64 characters: small letters, digits, . _ - @."
SHORT = "At least 12 characters."
LONG = "At most 128 characters."
HOLDS_NAME = "The name stands in it."
ROW = "That is one character, or a row like 123456, again and again."
KNOWN = "This password is on the lists that thieves try first."


def name_of(user: str) -> str:
    """The name as it is kept: capitals count as small letters."""
    return user.lower()


def text_of(password: str) -> str:
    """The password as it is hashed (NFC), so that the same letters typed on another keyboard are the same ones."""
    return unicodedata.normalize("NFC", password)


@lru_cache
def _known() -> frozenset[str]:
    return frozenset(line.casefold() for line in gzip.decompress(LIST.read_bytes()).decode().split("\n") if line)


def _step(a: str, b: str) -> int:
    """How far b stands after a; digits go round, so that 90 is a step like 89."""
    if a in "0123456789" and b in "0123456789":
        return (int(b) - int(a) + 1) % 10 - 1       # -1..8
    return ord(b) - ord(a)


def _straight(part: str) -> bool:
    """1234, dcba, 7890: each character one step after, or each one before, the one in front of it."""
    return len(part) == 1 or {_step(a, b) for a, b in zip(part, part[1:])} in ({1}, {-1})


def _again(text: str) -> bool:
    return any(_straight(text[:size]) and text == (text[:size] * len(text))[:len(text)]
               for size in range(1, len(text) + 1))


def check(user: str, password: str, pc_names=()) -> str:
    """The sentence for him, "" when both are good. The names of the PCs count as names too, those of four
    characters or more (a shorter one stands in too many words)."""
    name, secret = name_of(user), text_of(password)
    if not _NAME.fullmatch(name):
        return NAME
    if len(secret) < 12:
        return SHORT
    if len(secret) > 128:
        return LONG
    folded = secret.casefold()
    if name in folded or any(len(pc) >= 4 and pc.casefold() in folded for pc in pc_names):
        return HOLDS_NAME
    if _again(folded):
        return ROW
    return KNOWN if folded in _known() else ""
