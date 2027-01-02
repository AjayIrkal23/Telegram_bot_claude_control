"""The login in an address, for mask_words.py. A password may hold "@", "/", "://" or a space, and a path may hold an
"@" too: what is surely a host ends the login, in doubt it is hidden. Strangers write what is read here: linear time."""
import re

from .mask_rules import BARE, HIDE, REST, flags_of, secret_name

LOGIN = re.compile(r"://[^/:]*:(?!\d+(?:/|$))")         # `://user:`, not `://host:80`
ADDRESS = re.compile(r"[A-Za-z][A-Za-z0-9+.-]*://")     # an argument that begins with one
# localhost, a dotted name, an IPv6 address or a name with its port: no part of a password looks so
_HOST = re.compile(r"\[|localhost(?![\w.-])|[\w-]*\.|[\w-]+:\d+(?![\w.-])")
_LATER = re.compile(r"(?<!/)@")                         # `/@scope/pkg` is a path
# a password with a space that no quote of its own holds together: in a sentence, or digits and then a space
_SPACED = re.compile(r"(?<![A-Za-z0-9+.-])([A-Za-z][A-Za-z0-9+.-]*://([^\s/:@'\"]*):)([^'\"\n/\\]{0,128})@(?=[\w\[])")
_SEPARATE = re.compile(r"\s(?:&&|\|\||[|;&]|--?[A-Za-z])")          # then it is a command line, not one password


def login(word: str) -> str:
    """user:password@ in an address, with a scheme or without, and the webhooks whose path is the secret."""
    for mark in ("hooks.slack.com/services/", "/api/webhooks/"):
        found = word.find(mark)
        if found >= 0 and "://" in word:
            return word[:found + len(mark)] + HIDE
    if "@" not in word:
        return word
    pieces = word.split("://")
    if len(pieces) == 1:
        colon, at = word.find(":"), word.rfind("@")
        if not 0 <= colon < at or word.startswith("sha256:", at + 1):
            return word
        return word[:max(word.rfind(mark, 0, colon) for mark in "='\"/") + 1] + HIDE + word[at:]
    pieces = _whole(pieces)
    for n in range(1, len(pieces)):
        pieces[n] = _hidden(pieces[n], pieces[n - 1].endswith(("http", "https")))
    return "://".join(pieces)


def _whole(pieces: list[str]) -> list[str]:
    """A "://" inside a password begins no new address: before it stand "user:" and neither a host nor a path."""
    groups, going = [[pieces[0]]], False
    for piece in pieces[1:]:
        if going:
            groups[-1].append(piece)
        else:
            groups.append([piece])
        name, colon, _ = piece.partition(":")
        begun = colon and not _HOST.match(name) and ("@" not in piece or not _HOST.match(piece, piece.rfind("@") + 1))
        going = not any(mark in piece for mark in "/,;") and bool(begun or going and "@" not in piece)
    return ["://".join(group) for group in groups]


def _hidden(address: str, web: bool) -> str:
    """One address from behind its "://", without its login."""
    host = address.partition("/")[0]        # with a "?" or "#" too: cameras take a password that has one
    if "@" in host:
        end = host.rfind("@")
        if not _HOST.match(host, end + 1):  # `p@ss/w@host`: the password goes on behind the "/"
            end = max([end, *(found.start() for found in _LATER.finditer(address, len(host)))])
        return HIDE + address[end:]
    port = re.split(r"[?#]", host)[0].rpartition(":")
    if not port[1] or "@" not in address:
        return address
    if not (web and port[2].isdigit()):     # a password with a "/", "?" or "#" in it
        return HIDE + address[address.rfind("@"):]
    # on the web a number there is a port and a later "@" part of the path, unless the name before it is no host
    ends = [] if _HOST.match(port[0]) else [found.start() for found in _LATER.finditer(address)]
    return HIDE + address[ends[-1]:] if ends else address


def _announcing(word: str) -> bool:
    """A program or a word that says what follows is secret: taken away, what follows would show."""
    return flags_of(word.rpartition("/")[2]) is not None or word in REST or word.lower() in BARE or secret_name(word)


def spaced(text: str) -> str:
    """A login with a space in it, which word by word reading would take for an address and some words."""
    def one(found: re.Match) -> str:
        secret, words = found[3], found[3].split()
        if (not any(c.isspace() for c in secret) or _HOST.match(found[2]) or _SEPARATE.search(secret)
                or any(map(_announcing, words[1:]))):
            return found[0]
        quoted = found.string[found.start() - 1:found.start()] in ("'", '"')
        if quoted and words and not words[0].isdigit():     # mask_words.py reads the quote itself
            return found[0]
        return f"{found[1]}{HIDE}@"
    return _SPACED.sub(one, text) if "://" in text else text
