"""The word by word half of mask.py: what a flag, a header, a quote or a pipe announces as secret (mask_rules.py).
What it reads comes from strangers, so every pattern here runs in linear time."""
import re

from .mask_address import ADDRESS, LOGIN, login, spaced
from .mask_rules import (BARE, HIDE, PATH_STARTS, PLACE, REST, REST_AFTER, SCHEMES, cluster_of, flags_of, handed_over,
                         secret_name)

NAME = re.compile(r"[A-Za-z0-9_.-]+")
_PIECES = re.compile(r"\s+|\S+")
# a name and its separator, tried only where a run of name characters starts, so it never backs off far. In JSON that
# stands inside a quoted text the quote behind the name has a backslash of its own
_PAIR = re.compile(r"(?<![A-Za-z0-9_.-])([A-Za-z0-9_.-]+)(?:\\*[\"'])?([=:])")
_OPTION = re.compile(r"--[A-Za-z][A-Za-z0-9_-]*(=|$)|-[A-Za-z]$")
_GLUED = re.compile(r"[\"';&|()`{}]+")        # what may stand before a program's name without a space: `x;mysql`, `$(`

# quotes, as a shell and JSON read them
_UNQUOTED = re.compile(r"[^\"'\\]*(?:\\.[^\"'\\]*)*", re.S)
_TO_DOUBLE = re.compile(r"[^\"\\]*(?:\\.[^\"\\]*)*\"", re.S)
_ESCAPED = re.compile(r"\\+[\"']")              # JSON inside a quoted text: \"value\"


def _still_open(word: str, quote: str = "") -> str:
    """What keeps a value going behind this word: its open quote, a backslash (the space belongs to it), or "" when the
    value ends here. `quote` is what was open before the word."""
    at = 0
    if not quote and (escaped := _ESCAPED.match(word)):
        quote, at = escaped[0], escaped.end()
    while True:
        if quote not in ("", "\\"):
            if quote == '"':
                found = _TO_DOUBLE.match(word, at)
                end = found.end() if found else -1
            else:
                end = word.find(quote, at)
                end = end + len(quote) if end >= 0 else -1
            if end < 0:
                return quote
            at = end
            if word[at:at + 1] in (",", ";", "&", "|", ")", "]", "}", ""):          # not glued to a further piece
                return ""
        at = _UNQUOTED.match(word, at).end()
        if at == len(word):
            return ""
        quote, at = word[at], at + 1
        if quote == "\\":
            return quote


def _login_goes_on(word: str) -> str:
    """The quoted `rtsp://admin:two words@host` in its first word: what stands before the login, "" for other words."""
    found = LOGIN.search(word)
    begin = word[:found.start() + 3] if found else ""
    return begin if _pair(begin)[0] == begin else ""        # else all of it is the value of a secret name


def _pair(part: str) -> tuple[str, str]:
    """name=secret and name: secret. Returns the part and what is still to hide: "header" or an open quote."""
    for match in _PAIR.finditer(part):
        name, at = match[1].lstrip("-"), match.start()
        # "name:" only where a header or a JSON key can stand, not in a path or before a port
        if not secret_name(name) or (match[2] == ":" and at and part[at - 1] not in "\"'{,([="):
            continue
        rest = part[match.end():]
        if rest.strip("'\"").lower() in SCHEMES:        # `Authorization:Bearer x`
            return part, "header"
        if not rest:
            return part, "header" if match[2] == ":" else ""
        if name.lower().endswith(PLACE) and rest.lstrip("\"'").startswith(PATH_STARTS):
            continue
        # a quote of its own counts first, else the one in which name and value stand together: 'X-Key:two words'
        around = "" if rest[0] in "\"'" else _still_open(part[:match.end()])
        return part[:match.end()] + HIDE, _still_open(rest, around)
    return part, ""


def _announces(word: str) -> bool:
    """`--password x`, `password x`, `aws_secret_access_key x`, nmcli's `wifi-sec.psk x`."""
    if word.startswith("-"):
        name = word.lstrip("-")
        return bool(NAME.fullmatch(name)) and secret_name(name) and not name.startswith(("no-", "ask-"))
    if word.lower() in BARE:
        return True
    if "_" not in word and "." not in word:
        return False
    key = word[max(word.rfind("/"), word.rfind(":")) + 1:]          # npm's `//registry/:_authToken x`
    if not NAME.fullmatch(key) or ("/" in word and ":" not in word):
        return False                                                # a path, which only says where
    if "." not in key:
        return "_" in key and secret_name(key)                      # a setting's or a variable's name
    return secret_name(key.rsplit(".", 1)[1])


class Reader:
    """Reads word after word and remembers what the ones before announced."""

    def __init__(self):
        self.next = ""          # "flag" or "header": the next word; "rest": all that follows; "done": swallow
        self.flag = ""
        self.quote = ""         # inside a secret of several words: what keeps it open, see _still_open
        # of every program named so far: the name of another one may stand among the arguments of the first
        self.programs: set[str] = set()
        self.flags: set[str] = set()
        self.clusters: set[re.Pattern] = set()

    def word(self, word: str) -> str:
        """What to show for it; "" drops it."""
        if self.quote:
            self.quote = _still_open(word, self.quote)
            return ""
        if self.next in ("rest", "done"):
            shown, self.next = HIDE if self.next == "rest" else "", "done"
            return shown
        if self.next:
            if word in ("=", ":") or (self.next == "header" and word.strip("'\"").lower() in SCHEMES):
                return word
            path = (self.next == "flag" and word.startswith(PATH_STARTS)
                    and (self.flag.endswith(PLACE) or self.flag == "-auth"))         # the X server's cookie file
            self.next = ""
            if not (path or _OPTION.match(word)):           # else: it was no value, read it as any word
                self.quote = _still_open(word)
                return HIDE
        plain = word.isalnum()                              # most words: nothing in them to take apart
        name = word if plain else _GLUED.split(word.strip("'\""))[-1].rpartition("/")[2]
        if name in REST or not self.programs.isdisjoint(REST_AFTER.get(name.lower(), ())):
            self.next = "rest"
            return word
        if (flags := flags_of(name)) is not None and name not in self.programs:
            self.programs.add(name)
            self.flags.update(flags)
            if cluster := cluster_of(name):
                self.clusters.add(cluster)
        if word in self.flags:
            self.next, self.flag = "flag", word
            return word
        if plain and word.lower() not in BARE:
            return word
        return self._attached(word) or self._plain(word)

    def _attached(self, word: str) -> str:
        """`-pSECRET`, `/p:SECRET`, `--eval=SECRET`, `-sSu` of the programs at hand; "" for any other word."""
        for cluster in self.clusters:
            if found := cluster.match(word):
                if found.end() == len(word):
                    self.next, self.flag = "flag", word
                    return word
                return self._cut(word, found.end())
        for flag in self.flags:
            if word.startswith(f"{flag}="):
                return self._cut(word, len(flag) + 1)
            glued = len(flag) == 2 or flag == "-hp" or flag.endswith(":")         # its value may stand right behind it
            if glued and len(word) > len(flag) and word.startswith(flag):
                return self._cut(word, len(flag))
        return ""

    def _cut(self, word: str, at: int) -> str:
        self.quote = _still_open(word[at:])
        return word[:at] + HIDE

    def _plain(self, word: str) -> str:
        if "://" in word and (begin := _login_goes_on(word)) and (quote := _still_open(word)):
            self.quote = quote
            return begin + HIDE
        shown = login(word)
        begin = shown[:shown.find("://") + 3]
        # each part of an address's query on its own, unless the whole address is the value of a secret name
        if "://" in shown and "?" in shown and _pair(begin)[0] == begin:
            head, _, query = shown.partition("?")
            return f"{_pair(head)[0]}?{'&'.join(_pair(part)[0] for part in query.split('&'))}"
        shown, open_ = _pair(shown)
        if open_ == "header":
            if quote := _still_open(word):          # 'Authorization: ...' as one quoted header
                self.quote = quote
                return f"{shown} {HIDE}"
            self.next, self.flag = "header", ""
        else:
            self.quote = open_
            if shown == word and _announces(word):
                self.next, self.flag = "flag", word.lower()
        return shown

    def text(self, text: str) -> str:
        out, space = [], ""
        for piece in _PIECES.findall(spaced(handed_over(text))):
            if piece.isspace():
                space = piece
                continue
            if shown := self.word(piece):
                out.append(space + shown)
            space = ""
        return "".join(out) + space

    def element(self, element: str, previous: str) -> str:
        """One argument of an argv is one value, unless it is a script after -c or a whole process title."""
        element = element.replace("\0", " ")
        if ADDRESS.match(element):                      # one address, also with a space in its password
            element = login(element)
        pair = _PAIR.match(element)
        if self.next or not any(c.isspace() for c in element):
            shown = self.word(element)
        elif attached := self._attached(element):       # one argument, so all of it is that flag's value
            shown = attached
        elif (pair and pair.end() < len(element) and secret_name(pair[1].lstrip("-"))
              and not (previous.startswith("-") and previous.endswith("c"))):
            shown = element[:pair.end()] + (" " if pair[2] == ":" else "") + HIDE
        else:
            shown = self.text(element)
        self.quote = ""
        return shown
